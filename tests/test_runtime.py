import threading
from datetime import timedelta
from unittest.mock import Mock

import pytest

from vibelens.domain import Message, Prediction, stamp, utcnow
from vibelens.runtime import Manager, Run
from vibelens.sentiment import FixtureAnalyzer
from vibelens.store import Store


def test_save_reopen_and_delete(store):
    sid = store.create("synthetic", "demo")
    msg = Message("one", "I love this", stamp())
    assert len(store.ingest(sid, [msg], "token")) == 1
    assert store.ingest(sid, [msg], "token") == []
    store.predict(sid, "one", Prediction("classified", "positive", {"negative": .1, "neutral": .1, "positive": .8}))
    store.marker(sid, "Announcement")
    store.label(sid, "one", "positive", "test")
    reopened = Store(store.path)
    assert reopened.session(sid)["checkpoint"] == "token"
    assert reopened.comments(sid)[0]["scores"]["positive"] == .8
    assert reopened.comments(sid)[0]["reference_label"] == "positive"
    assert len(reopened.markers(sid)) == 1
    with pytest.raises(ValueError):
        reopened.delete(sid)
    reopened.update(sid, state="completed")
    reopened.delete(sid)
    assert reopened.comments(sid) == reopened.markers(sid) == []


def test_atomic_page_rollback_does_not_advance_checkpoint(store):
    sid = store.create("live", "test")
    store.ingest(sid, [], "before")
    bad = Message("bad", "text", "invalid date")
    with pytest.raises(ValueError):
        store.ingest(sid, [Message("valid", "text", stamp()), bad], "after")
    assert store.comments(sid) == [] and store.session(sid)["checkpoint"] == "before"


def test_bounded_queue_records_skipped(store):
    sid = store.create("synthetic", "demo")
    run = Run(store, sid, FixtureAnalyzer(), capacity=1)
    run.enqueue([Message("1", "one", stamp()), Message("2", "two", stamp())], "page")
    assert [r["status"] for r in store.comments(sid)] == ["pending", "skipped"]
    assert store.session(sid)["checkpoint"] == "page"
    assert len(store.comments(sid)) == 2


def test_start_stop_and_duplicate_worker_prevention(store):
    manager = Manager(store)
    try:
        sid = manager.start_synthetic(speed=1)
        with pytest.raises(ValueError, match="already active"):
            manager.start_synthetic()
        assert manager.stop()
        assert store.session(sid)["state"] == "stopped"
        assert manager.run.done.is_set()
    finally:
        manager.close()


def test_full_demo_and_replay_same_predictions_and_markers(store):
    manager = Manager(store)
    try:
        sid = manager.start_synthetic(speed=10000)
        assert manager.run.done.wait(10)
        original = store.comments(sid)
        assert len(original) == 36
        assert store.session(sid)["state"] == "completed"
        assert not any(r["status"] == "pending" for r in original)
        replay_id = manager.start_replay(sid, speed=10000)
        assert manager.run.done.wait(10)
        replay = store.comments(replay_id)
        assert [(r["message_id"], r["scores"], r["published_at"]) for r in replay] == [(r["message_id"], r["scores"], r["published_at"]) for r in original]
        assert [m["at"] for m in store.markers(sid)] == [m["at"] for m in store.markers(replay_id)]
        assert store.session(replay_id)["source_mode"] == "synthetic"
    finally:
        manager.close()


def test_end_stream_finishes_and_drains_queue(store):
    client = Mock()
    client.discover.return_value = ("abcdefghijk", "Test live", "chat")
    client.responses.return_value = iter([{"items": [{"id": "e", "snippet": {
        "type": "CHAT_ENDED_EVENT", "publishedAt": stamp()}}], "offlineAt": stamp()}])
    manager = Manager(store)
    try:
        sid = manager.start_live("abcdefghijk", client=client)
        assert manager.run.done.wait(10)
        assert store.session(sid)["state"] == "ended"
        assert store.comments(sid)[0]["status"] == "non_text"
    finally:
        manager.close()


def test_stop_interrupts_collector_and_waits_for_inflight_batch(store):
    entered, release = threading.Event(), threading.Event()
    class Slow:
        def analyze(self, messages):
            entered.set()
            release.wait(3)
            return {m.id: Prediction("non_text") for m in messages}
    sid = store.create("synthetic", "test")
    run = Run(store, sid, Slow())
    def target():
        run.enqueue([Message("1", "", stamp())])
        run.stop_event.wait(3)
    run.start(target)
    assert entered.wait(2)
    assert not run.stop(timeout=.01)
    assert store.session(sid)["state"] == "stopping"
    release.set()
    assert run.done.wait(3)
    assert store.session(sid)["state"] == "stopped"


def test_process_lock_and_crash_recovery(store):
    sid = store.create("live", "old")
    store.ingest(sid, [Message("pending", "text", stamp())])
    manager = Manager(store)
    try:
        assert store.session(sid)["state"] == "interrupted"
        assert store.comments(sid)[0]["status"] == "failed"
        with pytest.raises(RuntimeError, match="Another VibeLens"):
            Manager(store)
    finally:
        manager.close()


def test_virtual_replay_clock_advances_through_empty_intervals(store):
    now = utcnow()
    sid = store.create("synthetic", "source", cursor=stamp(now + timedelta(seconds=30)))
    store.ingest(sid, [Message("1", "x", stamp(now))])
    store.predict(sid, "1", Prediction("unsupported"))
    store.update(sid, state="completed")
    manager = Manager(store)
    try:
        replay = manager.start_replay(sid, speed=1000)
        assert manager.run.done.wait(5)
        assert manager.clock(replay) >= now + timedelta(seconds=30)
    finally:
        manager.close()


def test_stop_does_not_overwrite_terminal_state(store):
    sid = store.create("synthetic", "done")
    store.update(sid, state="completed")
    store.request_stop(sid)
    assert store.session(sid)["state"] == "completed"


def test_processing_failure_persists_as_failed(store):
    analyzer = Mock()
    analyzer.analyze.side_effect = RuntimeError("model unavailable")
    analyzer.revision = "not loaded"
    sid = store.create("synthetic", "failed inference")
    run = Run(store, sid, analyzer)
    run.start(lambda: run.enqueue([Message("one", "Test text", stamp())]))
    assert run.done.wait(3)
    assert store.comments(sid)[0]["status"] == "failed"
    assert store.comments(sid)[0]["label"] is None
