from __future__ import annotations

from typing import Any, Callable, Protocol

from ..jobs import Job

Update = Callable[[str, float, str], None]


class Engine(Protocol):
    name: str

    def analyze(self, job: Job, update: Update) -> dict[str, Any]:
        """Return a normalized result (see prompts.RESULT_SCHEMA)."""

    def chat(self, job: Job, result: dict[str, Any], question: str) -> str:
        """Answer a question about the analyzed video; job.chat holds earlier turns."""
