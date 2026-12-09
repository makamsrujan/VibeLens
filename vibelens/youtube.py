"""Official YouTube discovery, gRPC streamList, and opt-in REST list transport."""
import os
import re
import threading
from urllib.parse import urlparse, parse_qs

import requests

from .domain import Message


class YouTubeError(Exception):
    def __init__(self, reason, transient=False, ended=False):
        super().__init__(reason)
        self.reason, self.transient, self.ended = reason, transient, ended


def video_id(value):
    value = value.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        return value
    if "://" not in value:
        value = "https://" + value
    try:
        url = urlparse(value)
        if url.scheme not in ("https", "http") or url.username or url.password or url.port:
            raise ValueError()
        host = (url.hostname or "").lower()
        parts = url.path.strip("/").split("/")
        result = ""
        if host in ("youtu.be", "www.youtu.be") and len(parts) == 1:
            result = parts[0]
        elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
            if url.path == "/watch":
                values = parse_qs(url.query).get("v", [])
                result = values[0] if len(values) == 1 else ""
            elif len(parts) == 2 and parts[0] in ("live", "embed", "shorts"):
                result = parts[1]
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", result):
            return result
    except (ValueError, TypeError):
        pass
    raise ValueError("Enter a valid YouTube watch/live URL, youtu.be link, or 11-character video ID")


def rest_error(response):
    try:
        error = response.json()["error"]["errors"][0]
        reason = error["reason"]
        reason = f"{reason}: {error.get('message', '')} (location: {error.get('location', 'unspecified')})"
    except (ValueError, KeyError, IndexError, TypeError):
        reason = f"http_{response.status_code}"
    # Never include URLs, response bodies, or exception strings containing credentials.
    transient = response.status_code >= 500 or reason in ("rateLimitExceeded", "userRateLimitExceeded")
    return YouTubeError(reason, transient=transient, ended=reason == "liveChatEnded")


def grpc_error(error, can_refresh=False):
    import grpc

    code = error.code()
    names = {
        grpc.StatusCode.FAILED_PRECONDITION: "Chat ended or disabled (gRPC cannot distinguish these)",
        grpc.StatusCode.PERMISSION_DENIED: "Access denied: check credentials and content permissions",
        grpc.StatusCode.UNAUTHENTICATED: "Invalid or expired credentials",
        grpc.StatusCode.NOT_FOUND: "Chat not found or inaccessible",
        grpc.StatusCode.INVALID_ARGUMENT: "Invalid request or continuation token",
        grpc.StatusCode.RESOURCE_EXHAUSTED: "Rate limit or quota exhausted; stopped to avoid repeated requests",
    }
    transient_codes = [grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED, grpc.StatusCode.INTERNAL]
    if can_refresh:
        transient_codes.append(grpc.StatusCode.UNAUTHENTICATED)
    return YouTubeError(
        names.get(code, f"Streaming failure: {code.name}"),
        transient=code in transient_codes,
    )


def parse_items(items):
    messages, ended = [], False
    for item in items:
        snippet = item.get("snippet", {})
        kind = snippet.get("type", "unknown")
        if kind in ("chatEndedEvent", "CHAT_ENDED_EVENT"):
            ended = True
        if not item.get("id") or not snippet.get("publishedAt"):
            continue
        text = snippet.get("textMessageDetails", {}).get("messageText", "")
        messages.append(Message(item["id"], text, snippet["publishedAt"], kind))
    return messages, ended


class YouTubeClient:
    def __init__(self, api_key="", oauth_token="", transport="stream", http=None):
        refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
        client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
        client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
        token_uri = os.getenv("YOUTUBE_TOKEN_URI", "https://oauth2.googleapis.com/token").strip()
        has_refresh = bool(refresh_token and client_id and client_secret)

        if not api_key and not oauth_token and not has_refresh:
            raise ValueError("Set YOUTUBE_API_KEY or YOUTUBE_OAUTH_TOKEN in .env")
        if transport not in ("stream", "poll"):
            raise ValueError("Unknown transport")

        self.api_key, self.oauth_token, self.transport = api_key, oauth_token, transport
        self._creds = None
        if not api_key and has_refresh:
            from google.oauth2.credentials import Credentials

            self._creds = Credentials(
                token=None,
                refresh_token=refresh_token,
                token_uri=token_uri,
                client_id=client_id,
                client_secret=client_secret,
                scopes=["https://www.googleapis.com/auth/youtube.readonly"],
            )

        self.http = http or requests.Session()
        self._channel = None
        self._close_lock = threading.Lock()
        self.closed = False

    def _active_bearer_token(self):
        if self._creds is not None:
            if not self._creds.valid:
                from google.auth.transport.requests import Request

                self._creds.refresh(Request())
            return self._creds.token
        return self.oauth_token

    def _get(self, resource, **params):
        bearer = self._active_bearer_token()
        headers = {"Authorization": "Bearer " + bearer} if bearer else {"X-Goog-Api-Key": self.api_key}
        try:
            response = self.http.get(
                "https://www.googleapis.com/youtube/v3/" + resource,
                params=params,
                headers=headers,
                timeout=(5, 15),
            )
        except requests.RequestException:
            raise YouTubeError("Network failure reaching YouTube", transient=True) from None
        if not response.ok:
            raise rest_error(response)
        try:
            return response.json()
        except ValueError:
            raise YouTubeError("Invalid JSON from YouTube", transient=True) from None

    def discover(self, value):
        vid = video_id(value)
        response = self._get("videos", part="snippet,liveStreamingDetails", id=vid)
        items = response.get("items", [])
        if not items:
            raise YouTubeError("Video missing, private, or inaccessible")
        item = items[0]
        details = item.get("liveStreamingDetails", {})
        chat = details.get("activeLiveChatId")
        if not chat:
            raise YouTubeError(
                "No active chat: broadcast inactive, ended, chat disabled, or inaccessible",
                ended=bool(details.get("actualEndTime")),
            )
        return vid, item.get("snippet", {}).get("title", vid), chat

    def responses(self, chat, token, stop):
        if self.transport == "poll":
            while not stop.is_set():
                response = self._get(
                    "liveChat/messages",
                    liveChatId=chat,
                    part="id,snippet",
                    **({"pageToken": token} if token else {}),
                )
                yield response
                token = response.get("nextPageToken", token)
                # Server minimum is mandatory. Missing interval: conservative five seconds.
                delay = max(0.1, response.get("pollingIntervalMillis", 5000) / 1000)
                if stop.wait(delay):
                    return
            return

        import grpc
        from google.protobuf.json_format import MessageToDict
        from .proto import stream_list_pb2 as pb, stream_list_pb2_grpc as rpc

        channel = grpc.secure_channel(
            "dns:///youtube.googleapis.com:443",
            grpc.ssl_channel_credentials(),
            options=[("grpc.keepalive_time_ms", 60000), ("grpc.keepalive_timeout_ms", 20000)],
        )
        with self._close_lock:
            if self.closed:
                channel.close()
                return
            self._channel = channel

        bearer = self._active_bearer_token()
        metadata = (("authorization", "Bearer " + bearer),) if bearer else (("x-goog-api-key", self.api_key),)
        try:
            stub = rpc.V3DataLiveChatMessageServiceStub(channel)
            request = pb.LiveChatMessageListRequest(
                live_chat_id=chat, part=["id", "snippet"], page_token=token or ""
            )
            # A quiet stream stays open; keepalive detects broken peers without polling chat.
            for response in stub.StreamList(request, metadata=metadata):
                data = MessageToDict(response)
                for item in data.get("items", []):
                    if item.get("snippet", {}).get("type") == "TEXT_MESSAGE_EVENT":
                        item["snippet"]["type"] = "textMessageEvent"
                yield data
                if stop.is_set():
                    return
        except grpc.RpcError as exc:
            if not stop.is_set():
                if self._creds is not None and exc.code() == grpc.StatusCode.UNAUTHENTICATED:
                    self._creds.expiry = None
                raise grpc_error(exc, can_refresh=self._creds is not None) from None
        finally:
            channel.close()
            with self._close_lock:
                self._channel = None

    def close(self):
        with self._close_lock:
            self.closed = True
            if self._channel:
                self._channel.close()

    # requests.Session.close() is called after collector exits to avoid concurrent mutation.
    def dispose(self):
        self.http.close()


def collect(client, chat, initial_token, stop, on_page, on_status, max_retries=5, wait=None):
    """Retry only transient errors; checkpoint is advanced by on_page after durable ingestion."""
    token, failures = initial_token, 0
    wait = wait or stop.wait
    while not stop.is_set():
        try:
            on_status("connecting", "Opening official YouTube transport")
            for response in client.responses(chat, token, stop):
                if stop.is_set():
                    return "stopped"
                messages, chat_ended = parse_items(response.get("items", []))
                next_token = response.get("nextPageToken", token)
                on_page(messages, next_token)
                token = next_token
                on_status("connected", "Connected; no new messages means quiet chat")
                failures = 0
                if response.get("offlineAt") or chat_ended:
                    return "ended"
            if not stop.is_set():
                raise YouTubeError("Streaming connection closed", transient=True)
        except YouTubeError as error:
            if error.ended:
                return "ended"
            if not error.transient or failures >= max_retries:
                on_status("error", error.reason)
                return "error"
            delay = min(2 ** failures, 30)
            failures += 1
            on_status("reconnecting", f"{error.reason}; retry {failures}/{max_retries} in {delay}s")
            if wait(delay):
                return "stopped"
    return "stopped"
