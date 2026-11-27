from dataclasses import dataclass, field
from datetime import datetime, timezone

LABELS = ("negative", "neutral", "positive")
EXCLUDED = ("uncertain", "unsupported", "non_text", "failed", "skipped", "pending")
TERMINAL = ("stopped", "completed", "ended", "error", "interrupted")


def utcnow():
    return datetime.now(timezone.utc)


def stamp(value=None):
    return (value or utcnow()).astimezone(timezone.utc).isoformat(timespec="microseconds")


def moment(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if result.tzinfo is None:
        raise ValueError("Timestamp must include a timezone")
    return result.astimezone(timezone.utc)


@dataclass
class Message:
    id: str
    text: str
    published_at: str
    kind: str = "textMessageEvent"
    received_at: str = field(default_factory=stamp)
    fixture: dict | None = None


@dataclass
class Prediction:
    status: str
    label: str | None = None
    scores: dict = field(default_factory=dict)
    normalized: str = ""
    language: str = "unknown"
    reason: str = ""
    model_id: str = ""
    revision: str = ""
    inference_ms: float = 0

    def asdict(self):
        from dataclasses import asdict
        return asdict(self)
