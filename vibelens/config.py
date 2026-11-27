"""Resolve deployment settings before importing Hugging Face libraries."""
import os
from pathlib import Path

VERIFIED_REVISION = "3216a57f2a0d9c45a2e6c20157c20c49fb4bf9c7"
SETTING_NAMES = {
    "YOUTUBE_API_KEY", "YOUTUBE_OAUTH_TOKEN", "VIBELENS_DB", "HF_HOME",
    "MODEL_REVISION", "MODEL_LOCAL_ONLY", "UNCERTAINTY_THRESHOLD",
    "QUEUE_CAPACITY", "BATCH_SIZE", "VIBELENS_CLOUD", "APP_PASSWORD",
}


def boolean(value):
    text = str(value).strip().lower()
    if text not in ("true", "false", "1", "0"):
        raise ValueError("Boolean settings must be true or false")
    return text in ("true", "1")


def configure(secrets=None, environ=None):
    """Known root-level Streamlit secrets override .env/environment; defaults fill gaps.

    Called before importing transformers/huggingface_hub, whose cache constants are
    initialized on import. Unknown secrets are never copied into the environment.
    """
    environ = os.environ if environ is None else environ
    for key in SETTING_NAMES:
        if secrets is not None and key in secrets:
            value = secrets[key]
            if not isinstance(value, (str, int, float, bool)):
                raise ValueError(f"{key} must be a scalar setting")
            environ[key] = str(value).lower() if isinstance(value, bool) else str(value)
    cloud = boolean(environ.get("VIBELENS_CLOUD", "false"))
    defaults = {
        "HF_HOME": str(Path(__file__).resolve().parents[1] / "models" / "huggingface"),
        "MODEL_REVISION": VERIFIED_REVISION,
        "MODEL_LOCAL_ONLY": "false",
        "VIBELENS_DB": "storage/vibelens.sqlite3",
        "QUEUE_CAPACITY": "100" if cloud else "500",
        "BATCH_SIZE": "4" if cloud else "16",
    }
    for key, value in defaults.items():
        environ.setdefault(key, value)
    for key in ("VIBELENS_CLOUD", "MODEL_LOCAL_ONLY"):
        if key in environ:
            environ[key] = str(boolean(environ[key])).lower()
    return cloud
