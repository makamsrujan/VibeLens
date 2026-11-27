"""One process owns the database workers; reruns only read the cached manager."""
import atexit
import json
import os
import queue
import threading
import time
from datetime import timedelta
from pathlib import Path

from .domain import Message, Prediction, stamp, moment, utcnow, TERMINAL
from .sentiment import TransformerAnalyzer, FixtureAnalyzer
from .youtube import YouTubeClient, collect

DATA = Path(__file__).resolve().parent / "data" / "synthetic.json"


class Run:
    def __init__(self, store, sid, analyzer, capacity=500, batch_size=16, client=None):
        self.store, self.sid, self.analyzer, self.client = store, sid, analyzer, client
        self.queue = queue.Queue(maxsize=capacity)
        self.batch_size = batch_size
        self.stop_event, self.collected = threading.Event(), threading.Event()
        self.done = threading.Event()
        self.final_state = "completed"
        self.worker = threading.Thread(target=self._process, daemon=True, name=f"inference-{sid[:6]}")
        self.collector = None
        self.virtual_origin = None
        self.real_origin = None
        self.speed = 1
        self.virtual_end = None

    def now(self):
        if self.virtual_origin is not None and self.real_origin is not None and not self.done.is_set():
            value = self.virtual_origin + timedelta(seconds=(time.monotonic() - self.real_origin) * self.speed)
            return min(value, self.virtual_end)
        return moment(self.store.session(self.sid)["cursor"])

    def start(self, target):
        def guarded():
            try:
                target()
            except Exception:
                self.final_state = "error"
                self.store.update(self.sid, detail="Collector failed; inspect configuration and retry in a new session")
            finally:
                if self.stop_event.is_set() and self.final_state != "error":
                    self.final_state = "stopped"
                self.store.update(self.sid, state="stopping", connection="disconnected", cursor=stamp(self.now()))
                self.collected.set()
                if self.client:
                    self.client.dispose()
        self.store.update(self.sid, state="running")
        self.worker.start()
        self.collector = threading.Thread(target=guarded, daemon=True, name=f"collector-{self.sid[:6]}")
        self.collector.start()

    def enqueue(self, messages, token=None):
        for msg in self.store.ingest(self.sid, messages, token):
            try:
                self.queue.put_nowait(msg)
            except queue.Full:
                self.store.predict(self.sid, msg.id, Prediction("skipped", reason="Bounded queue at capacity"))
        fields = {"last_response": stamp()}
        if self.virtual_origin is None:
            fields["cursor"] = stamp()
        self.store.update(self.sid, **fields)

    def _process(self):
        try:
            while not self.collected.is_set() or not self.queue.empty():
                batch = []
                try:
                    batch.append(self.queue.get(timeout=.1))
                except queue.Empty:
                    continue
                while len(batch) < self.batch_size:
                    try:
                        batch.append(self.queue.get_nowait())
                    except queue.Empty:
                        break
                try:
                    predictions = self.analyzer.analyze(batch)
                except Exception:
                    # No raw exception: HTTP/model exceptions can carry local secrets or URLs.
                    predictions = {m.id: Prediction("failed", reason="Inference failed; check model download and memory")
                                   for m in batch}
                for msg in batch:
                    self.store.predict(self.sid, msg.id, predictions[msg.id])
                    self.queue.task_done()
                if getattr(self.analyzer, "revision", "not loaded") != "not loaded":
                    self.store.update(self.sid, model_id=self.analyzer.model_id, revision=self.analyzer.revision)
        except Exception:
            self.final_state = "error"
            self.stop_event.set()
            if self.client:
                self.client.close()
            self.store.update(self.sid, detail="Storage/worker failure; stop and restart the application")
        finally:
            # Collector must finish before declaring terminal state or permitting a replacement run.
            self.collected.wait()
            self.store.update(self.sid, state=self.final_state, ended_at=stamp(), connection="disconnected")
            self.done.set()

    def stop(self, timeout=25):
        self.stop_event.set()
        if self.client:
            self.client.close()
        self.store.request_stop(self.sid)
        if self.collector:
            self.collector.join(timeout=timeout)
        self.worker.join(timeout=max(0, timeout))
        return self.done.is_set()

    def playback(self, messages, start, end, speed):
        self.virtual_origin, self.virtual_end = moment(start), moment(end)
        self.real_origin, self.speed = time.monotonic(), speed
        self.store.update(self.sid, connection="playback", cursor=stamp(self.virtual_origin))
        for msg in messages:
            delay = (moment(msg.published_at) - self.virtual_origin).total_seconds() / speed
            delay -= time.monotonic() - self.real_origin
            if self.stop_event.wait(max(0, delay)):
                return
            msg.received_at = stamp()
            self.enqueue([msg])
            self.store.update(self.sid, cursor=stamp(self.now()))
        remaining = (self.virtual_end - self.virtual_origin).total_seconds() / speed
        self.stop_event.wait(max(0, remaining - (time.monotonic() - self.real_origin)))
        self.store.update(self.sid, cursor=stamp(self.now()))


class Manager:
    def __init__(self, store, lock=True):
        self.store, self.run, self.mutex = store, None, threading.RLock()
        self.analyzer = TransformerAnalyzer(float(os.getenv("UNCERTAINTY_THRESHOLD", ".60")),
            os.getenv("MODEL_REVISION", "main"), os.getenv("MODEL_LOCAL_ONLY", "false").lower() == "true")
        self.lease = None
        if lock:
            # OS releases the lease on crash. Keep the handle alive for the cached manager lifecycle.
            self.lease = open(store.path + ".lock", "a+")
            try:
                if os.name == "nt":
                    import msvcrt
                    self.lease.seek(0)
                    self.lease.write("0")
                    self.lease.flush()
                    self.lease.seek(0)
                    msvcrt.locking(self.lease.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self.lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                self.lease.close()
                raise RuntimeError("Another VibeLens process owns this database. Stop it or use another VIBELENS_DB.") from None
        store.recover()
        atexit.register(self.close)

    def _available(self):
        if self.run and not self.run.done.is_set():
            raise ValueError("A session is already active. Stop it before starting another.")

    def _new_run(self, sid, analyzer, client=None):
        self.run = Run(self.store, sid, analyzer,
                       max(1, int(os.getenv("QUEUE_CAPACITY", "500"))),
                       max(1, int(os.getenv("BATCH_SIZE", "16"))), client)
        return self.run

    def start_synthetic(self, speed=10, real_model=False):
        with self.mutex:
            self._available()
            if speed <= 0:
                raise ValueError("Speed must be positive")
            data = json.loads(DATA.read_text())
            messages = [Message(**r) for r in data["messages"]]
            sid = self.store.create("synthetic", data["title"], cursor=data["start"],
                                    settings={"speed": speed, "analysis": "transformer" if real_model else "synthetic-fixture"})
            for marker in data["markers"]:
                self.store.marker(sid, marker["label"], marker["at"])
            run = self._new_run(sid, self.analyzer if real_model else FixtureAnalyzer())
            run.start(lambda: run.playback(messages, data["start"], data["end"], speed))
            return sid

    def start_replay(self, source_id, speed=10):
        with self.mutex:
            self._available()
            source = self.store.session(source_id)
            if not source or source["state"] not in TERMINAL:
                raise ValueError("Replay requires a saved, stopped session")
            if speed <= 0:
                raise ValueError("Speed must be positive")
            rows = self.store.comments(source_id)
            if not rows:
                raise ValueError("There are no saved messages to replay")
            fields = Prediction.__dataclass_fields__
            messages = [Message(r["message_id"], r["text"], r["published_at"], r["kind"],
                                fixture={k: r[k] for k in fields}) for r in rows]
            start = min(moment(source["cursor"]), moment(rows[0]["published_at"]))
            end = max(moment(source["cursor"]), moment(rows[-1]["published_at"]))
            sid = self.store.create("replay", "Replay · " + source["title"], source["video_id"],
                source_id, source["source_mode"] or source["mode"], {"speed": speed, "analysis": "saved predictions"},
                stamp(start))
            for marker in self.store.markers(source_id):
                self.store.marker(sid, marker["label"], marker["at"])
            run = self._new_run(sid, FixtureAnalyzer())
            # Prediction rows retain the originating model and revision.
            run.analyzer.model_id = source["model_id"] or "saved-predictions"
            run.analyzer.revision = source["revision"] or "unavailable"
            run.start(lambda: run.playback(messages, stamp(start), stamp(end), speed))
            return sid

    def start_live(self, value, transport="stream", client=None):
        with self.mutex:
            self._available()
            client = client or YouTubeClient(os.getenv("YOUTUBE_API_KEY", ""),
                                            os.getenv("YOUTUBE_OAUTH_TOKEN", ""), transport)
            # Discovery is read-only and bounded by HTTP timeouts; don't create a broken session.
            try:
                vid, title, chat = client.discover(value)
            except Exception:
                client.close()
                client.dispose()
                raise
            sid = self.store.create("live", title, vid, settings={"transport": transport,
                "threshold": self.analyzer.threshold, "requested_revision": self.analyzer.requested_revision})
            run = self._new_run(sid, self.analyzer, client)
            def target():
                def status(connection, detail):
                    self.store.update(sid, connection=connection, detail=detail)
                run.final_state = collect(client, chat, self.store.session(sid)["checkpoint"], run.stop_event,
                                          run.enqueue, status)
                self.store.update(sid, cursor=stamp())
            run.start(target)
            return sid

    def stop(self):
        with self.mutex:
            return self.run.stop() if self.run and not self.run.done.is_set() else True

    def clock(self, sid):
        if self.run and self.run.sid == sid and not self.run.done.is_set():
            if self.store.session(sid)["mode"] == "live":
                return utcnow()
            return self.run.now()
        return moment(self.store.session(sid)["cursor"])

    def close(self):
        self.stop()
        if self.lease and not self.lease.closed and (not self.run or self.run.done.is_set()):
            self.lease.close()
