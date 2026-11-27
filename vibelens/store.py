"""Short-lived SQLite connections; durable inbox and atomic continuation checkpoints."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

from .domain import Prediction, stamp, moment

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
 id TEXT PRIMARY KEY, mode TEXT NOT NULL, title TEXT NOT NULL, video_id TEXT,
 source_id TEXT, source_mode TEXT, state TEXT NOT NULL DEFAULT 'starting',
 connection TEXT NOT NULL DEFAULT 'starting', detail TEXT NOT NULL DEFAULT '',
 started_at TEXT NOT NULL, ended_at TEXT, cursor TEXT NOT NULL,
 checkpoint TEXT, last_response TEXT, model_id TEXT, revision TEXT,
 settings TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS comments (
 session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
 message_id TEXT NOT NULL, text TEXT NOT NULL, kind TEXT NOT NULL,
 published_at TEXT NOT NULL, received_at TEXT NOT NULL, processed_at TEXT,
 status TEXT NOT NULL DEFAULT 'pending', label TEXT, scores TEXT NOT NULL DEFAULT '{}',
 normalized TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT 'unknown',
 reason TEXT NOT NULL DEFAULT '', model_id TEXT NOT NULL DEFAULT '',
 revision TEXT NOT NULL DEFAULT '', inference_ms REAL NOT NULL DEFAULT 0,
 queue_delay_ms REAL, publication_delay_ms REAL, fixture TEXT,
 reference_label TEXT, reference_split TEXT,
 PRIMARY KEY(session_id, message_id)
);
CREATE INDEX IF NOT EXISTS comments_time ON comments(session_id,published_at);
CREATE TABLE IF NOT EXISTS markers (
 id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
 label TEXT NOT NULL, at TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            with con:
                yield con
        finally:
            con.close()

    def create(self, mode, title, video_id=None, source_id=None, source_mode=None, settings=None,
               cursor=None):
        sid = uuid.uuid4().hex
        with self.connect() as con:
            con.execute("""INSERT INTO sessions
                (id,mode,title,video_id,source_id,source_mode,started_at,cursor,settings)
                VALUES (?,?,?,?,?,?,?,?,?)""", (sid, mode, title, video_id, source_id, source_mode,
                stamp(), cursor or stamp(), json.dumps(settings or {})))
        return sid

    def update(self, sid, **fields):
        allowed = {"state", "connection", "detail", "ended_at", "cursor", "last_response",
                   "model_id", "revision", "checkpoint"}
        if not fields or not fields.keys() <= allowed:
            raise ValueError("Invalid session update")
        with self.connect() as con:
            con.execute(f"UPDATE sessions SET {','.join(f'{k}=?' for k in fields)} WHERE id=?",
                        (*fields.values(), sid))

    def request_stop(self, sid):
        with self.connect() as con:
            con.execute("UPDATE sessions SET state='stopping' WHERE id=? AND state IN ('starting','running')", (sid,))

    def session(self, sid):
        with self.connect() as con:
            row = con.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
        return dict(row) if row else None

    def sessions(self):
        with self.connect() as con:
            return [dict(r) for r in con.execute("SELECT * FROM sessions ORDER BY started_at DESC")]

    def ingest(self, sid, messages, token=None):
        """Commit the whole response before advancing its token; UNIQUE removes retransmissions."""
        inserted = []
        with self.connect() as con:
            for msg in messages:
                cur = con.execute("""INSERT OR IGNORE INTO comments
                    (session_id,message_id,text,kind,published_at,received_at,fixture)
                    VALUES (?,?,?,?,?,?,?)""", (sid, msg.id, msg.text, msg.kind,
                    stamp(moment(msg.published_at)), stamp(moment(msg.received_at)),
                    json.dumps(msg.fixture) if msg.fixture else None))
                if cur.rowcount:
                    inserted.append(msg)
            if token is not None:
                con.execute("UPDATE sessions SET checkpoint=? WHERE id=?", (token, sid))
        return inserted

    def predict(self, sid, mid, prediction: Prediction):
        now = stamp()
        with self.connect() as con:
            con.execute("""UPDATE comments SET processed_at=?,status=?,label=?,scores=?,normalized=?,
                language=?,reason=?,model_id=?,revision=?,inference_ms=?,
                queue_delay_ms=(julianday(?)-julianday(received_at))*86400000,
                publication_delay_ms=(julianday(?)-julianday(published_at))*86400000
                WHERE session_id=? AND message_id=? AND status='pending'""",
                (now, prediction.status, prediction.label, json.dumps(prediction.scores),
                 prediction.normalized, prediction.language, prediction.reason, prediction.model_id,
                 prediction.revision, prediction.inference_ms, now, now, sid, mid))

    def comments(self, sid):
        with self.connect() as con:
            rows = con.execute("SELECT * FROM comments WHERE session_id=? ORDER BY published_at,message_id",
                               (sid,)).fetchall()
        return [dict(r) | {"scores": json.loads(r["scores"]),
                           "fixture": json.loads(r["fixture"]) if r["fixture"] else None} for r in rows]

    def marker(self, sid, label, at=None):
        label = label.strip()
        if not label or len(label) > 100:
            raise ValueError("Use a marker label of 1–100 characters")
        at = stamp(moment(at)) if at else stamp()
        with self.connect() as con:
            con.execute("INSERT INTO markers VALUES (?,?,?,?)", (uuid.uuid4().hex, sid, label, at))

    def markers(self, sid):
        with self.connect() as con:
            return [dict(r) for r in con.execute("SELECT * FROM markers WHERE session_id=? ORDER BY at", (sid,))]

    def label(self, sid, mid, label, split):
        if label not in ("positive", "neutral", "negative", None) or split not in ("dev", "test"):
            raise ValueError("Invalid reference label or split")
        with self.connect() as con:
            con.execute("UPDATE comments SET reference_label=?,reference_split=? WHERE session_id=? AND message_id=?",
                        (label, split, sid, mid))

    def delete(self, sid):
        with self.connect() as con:
            row = con.execute("SELECT state FROM sessions WHERE id=?", (sid,)).fetchone()
            if row and row[0] not in ("stopped", "completed", "ended", "error", "interrupted"):
                raise ValueError("Stop the session before deleting it")
            con.execute("DELETE FROM sessions WHERE id=?", (sid,))

    def recover(self):
        with self.connect() as con:
            con.execute("""UPDATE sessions SET state='interrupted', connection='disconnected',
                detail='Application restarted; previous workers no longer exist', ended_at=?
                WHERE state IN ('starting','running','stopping')""", (stamp(),))
            con.execute("""UPDATE comments SET status='failed',reason='Interrupted before processing'
                WHERE status='pending'""")

    def export(self, sid):
        return {"format": "vibelens-session-v1", "exported_at": stamp(), "session": self.session(sid),
                "comments": self.comments(sid), "markers": self.markers(sid)}
