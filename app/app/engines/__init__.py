"""Analysis engines. Each one turns a job's video into a result dict and answers follow-up questions."""
from __future__ import annotations

from ..config import refresh_keys, settings
from .base import Engine


def available() -> dict[str, dict]:
    """Engines the server can run with its current configuration, for the UI."""
    refresh_keys()
    return {
        "gemini": {
            "ready": bool(settings.gemini_api_key),
            "youtube": True,
            "file": True,
            "label": "Gemini (watches the video directly)",
        },
        "claude": {
            "ready": bool(settings.anthropic_api_key),
            "youtube": settings.allow_youtube_download,
            "file": True,
            "label": "Claude (transcript + key frames)",
        },
        "mock": {
            "ready": settings.enable_mock,
            "youtube": True,
            "file": True,
            "label": "Test mode (no AI, sample output)",
        },
    }


def get(name: str) -> Engine:
    refresh_keys()
    if name == "gemini":
        from .gemini_engine import GeminiEngine

        return GeminiEngine()
    if name == "claude":
        from .claude_engine import ClaudeEngine

        return ClaudeEngine()
    if name == "mock":
        from .mock_engine import MockEngine

        return MockEngine()
    raise ValueError(f"Unknown engine: {name}")
