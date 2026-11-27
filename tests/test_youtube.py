import threading
from unittest.mock import Mock

import grpc
import pytest
import requests

from vibelens.youtube import (video_id, YouTubeClient, YouTubeError, parse_items,
                              collect, rest_error, grpc_error)
from vibelens.domain import stamp

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize("value", [VID, f"https://youtube.com/watch?v={VID}&t=10",
    f"https://www.youtube.com/live/{VID}?si=abc", f"https://youtu.be/{VID}",
    f"youtu.be/{VID}?t=3", f"https://m.youtube.com/watch?v={VID}",
    f"https://youtube.com/embed/{VID}", f"http://www.youtube.com/watch?v={VID}"])
def test_url_formats(value):
    assert video_id(value) == VID


@pytest.mark.parametrize("value", ["", "short", "https://evil.test/watch?v=" + VID,
    "https://youtube.com.evil.test/watch?v=" + VID, "https://youtube.com/watch?v=short",
    "ftp://youtube.com/watch?v=" + VID, "https://youtube.com/watch?v=" + VID + "&v=" + VID,
    "https://youtube.com@evil.test/watch?v=" + VID, "https://youtu.be:444/" + VID,
    "https://youtu.be/" + VID + "/oops", "https://youtube.com/live/"])
def test_invalid_urls(value):
    with pytest.raises(ValueError):
        video_id(value)


def client_with(items):
    response = Mock(ok=True)
    response.json.return_value = {"items": items}
    http = Mock()
    http.get.return_value = response
    return YouTubeClient("secret", http=http)


@pytest.mark.parametrize("item", [[], [{"snippet": {"title": "Waiting"}}],
    [{"liveStreamingDetails": {"actualEndTime": stamp()}}]])
def test_missing_or_inactive_chat(item):
    client = client_with(item)
    with pytest.raises(YouTubeError):
        client.discover(VID)


def test_discovery_and_no_author_request():
    client = client_with([{"snippet": {"title": "Test"}, "liveStreamingDetails": {"activeLiveChatId": "chat"}}])
    assert client.discover(VID) == (VID, "Test", "chat")
    assert client.http.get.call_args.kwargs["headers"] == {"X-Goog-Api-Key": "secret"}
    assert "key" not in client.http.get.call_args.kwargs["params"]


def test_non_text_and_end_event():
    messages, ended = parse_items([
        {"id": "1", "snippet": {"publishedAt": stamp(), "type": "newSponsorEvent", "displayMessage": "Joined!"}},
        {"id": "2", "snippet": {"publishedAt": stamp(), "type": "CHAT_ENDED_EVENT"}}])
    assert messages[0].text == "" and ended


def test_reconnect_continuation_and_dedup(store):
    sid = store.create("live", "test")
    stop = threading.Event()
    item = {"id": "same", "snippet": {"type": "textMessageEvent", "publishedAt": stamp(),
                                      "textMessageDetails": {"messageText": "I love this!"}}}
    tokens, statuses, delays = [], [], []
    class Client:
        def responses(self, chat, token, stop):
            tokens.append(token)
            if len(tokens) == 1:
                yield {"items": [item], "nextPageToken": "resume"}
                raise YouTubeError("Network", transient=True)
            yield {"items": [item], "nextPageToken": "end", "offlineAt": stamp()}
    def page(messages, token):
        store.ingest(sid, messages, token)
    result = collect(Client(), "chat", None, stop, page,
                     lambda s, d: statuses.append(s), wait=lambda s: delays.append(s) or False)
    assert result == "ended"
    assert tokens == [None, "resume"] and store.session(sid)["checkpoint"] == "end"
    assert len(store.comments(sid)) == 1 and "reconnecting" in statuses and delays == [1]


def test_permanent_errors_do_not_retry():
    client = Mock()
    client.responses.side_effect = YouTubeError("quotaExceeded")
    wait = Mock()
    assert collect(client, "c", None, threading.Event(), Mock(), Mock(), wait=wait) == "error"
    assert client.responses.call_count == 1
    wait.assert_not_called()


def test_transient_retries_bounded():
    client, wait = Mock(), Mock(return_value=False)
    client.responses.side_effect = YouTubeError("network", transient=True)
    assert collect(client, "c", None, threading.Event(), Mock(), Mock(), max_retries=3, wait=wait) == "error"
    assert client.responses.call_count == 4
    assert [x.args[0] for x in wait.call_args_list] == [1, 2, 4]


def test_polling_interval_and_continuation():
    client = client_with([])
    client.transport = "poll"
    client._get = Mock(side_effect=[{"nextPageToken": "t", "pollingIntervalMillis": 12789}, {"items": []}])
    stop = Mock()
    stop.is_set.return_value = False
    stop.wait.side_effect = [False, True]
    assert len(list(client.responses("chat", None, stop))) == 2
    assert stop.wait.call_args_list[0].args[0] == 12.789
    assert client._get.call_args_list[1].kwargs["pageToken"] == "t"


def test_network_redacted():
    client = client_with([])
    client.http.get.side_effect = requests.ConnectionError("https://host?key=SECRET")
    with pytest.raises(YouTubeError) as error:
        client.discover(VID)
    assert "SECRET" not in str(error.value) and error.value.transient


@pytest.mark.parametrize("reason,status,transient", [("quotaExceeded", 403, False),
    ("keyInvalid", 400, False), ("liveChatDisabled", 403, False),
    ("rateLimitExceeded", 403, True), ("backendError", 503, True)])
def test_error_taxonomy(reason, status, transient):
    response = Mock(status_code=status)
    response.json.return_value = {"error": {"errors": [{"reason": reason}]}}
    assert rest_error(response).transient is transient


def test_grpc_precondition_is_terminal_and_does_not_guess_ended():
    error = Mock()
    error.code.return_value = grpc.StatusCode.FAILED_PRECONDITION
    mapped = grpc_error(error)
    assert not mapped.transient and not mapped.ended
    assert "ended or disabled" in mapped.reason


def test_generated_protocol_and_grpc_wire(monkeypatch):
    from vibelens.proto import stream_list_pb2 as pb
    response = pb.LiveChatMessageListResponse(next_page_token="resume")
    item = response.items.add(id="msg")
    item.snippet.type = 1
    item.snippet.published_at = stamp()
    item.snippet.text_message_details.message_text = "Good work today"
    captured = {}
    class Stub:
        def __init__(self, channel): pass
        def StreamList(self, request, metadata):
            captured.update(request=request, metadata=metadata)
            return iter([response])
    monkeypatch.setattr("vibelens.proto.stream_list_pb2_grpc.V3DataLiveChatMessageServiceStub", Stub)
    monkeypatch.setattr(grpc, "secure_channel", lambda *a, **k: Mock())
    client = YouTubeClient("secret")
    pages = list(client.responses("chat", "previous", threading.Event()))
    assert captured["request"].page_token == "previous"
    assert captured["request"].live_chat_id == "chat"
    assert captured["metadata"] == (("x-goog-api-key", "secret"),)
    assert pages[0]["nextPageToken"] == "resume"
    assert parse_items(pages[0]["items"])[0][0].text == "Good work today"
