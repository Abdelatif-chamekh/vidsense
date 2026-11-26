"""Settings, read from environment variables or a local .env file."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Settings:
    # API keys (server side only, never sent to the browser)
    gemini_api_key: str = os.environ.get("GEMINI_API_KEY", "")
    anthropic_api_key: str = os.environ.get("ANTHROPIC_API_KEY", "")

    # Models
    # Gemini models, best first. VidSense uses the best one that is available right now.
    gemini_models: list[str] = [
        m.strip() for m in os.environ.get(
            "GEMINI_MODELS", "gemini-4-argon,gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash"
        ).split(",") if m.strip()
    ]
    claude_model: str = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
    whisper_model: str = os.environ.get("WHISPER_MODEL", "small")  # tiny / base / small / medium / large-v3
    whisper_device: str = os.environ.get("WHISPER_DEVICE", "cpu")

    # Pipeline limits
    # Look at the video every N seconds. Gemini samples at this rate; the Claude engine checks every
    # N seconds but keeps a frame only when the picture changed (at least one every MAX_FRAME_GAP s).
    frame_interval: float = max(1.0, float(os.environ.get("FRAME_INTERVAL", "1") or 1))
    change_threshold: float = float(os.environ.get("CHANGE_THRESHOLD", "0.03") or 0.03)  # 0-1, lower = more sensitive
    max_frame_gap: float = float(os.environ.get("MAX_FRAME_GAP", "20") or 20)
    max_frames: int = _int("MAX_FRAMES", 300)           # cap per video (evenly thinned out above this)
    frame_width: int = _int("FRAME_WIDTH", 768)
    max_upload_mb: int = _int("MAX_UPLOAD_MB", 700)
    max_parallel_jobs: int = _int("MAX_PARALLEL_JOBS", 2)

    # Downloading YouTube videos to your server breaks YouTube's Terms of Service.
    # Keep this off for a public product; the Gemini engine reads YouTube links without downloading.
    allow_youtube_download: bool = _bool("ALLOW_YOUTUBE_DOWNLOAD", False)

    # Test engine with fake AI output, so the app runs without any key
    enable_mock: bool = _bool("ENABLE_MOCK", True)

    data_dir: Path = Path(os.environ.get("DATA_DIR", ROOT / "data"))
    host: str = os.environ.get("HOST", "127.0.0.1")
    port: int = _int("PORT", 8000)


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)


def refresh_keys() -> None:
    """Re-read the API keys from .env, so a key pasted while the app runs works after a page refresh."""
    path = ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        key, sep, value = raw.strip().partition("=")
        if not sep or key.startswith("#"):
            continue
        value = value.strip().strip('"').strip("'")
        if key.strip() == "GEMINI_API_KEY":
            settings.gemini_api_key = value
        elif key.strip() == "ANTHROPIC_API_KEY":
            settings.anthropic_api_key = value
