"""Claude engine: Whisper hears the video, Claude looks at its key frames, then writes the result."""
from __future__ import annotations

import base64
import json
from typing import Any

from .. import media, prompts
from ..config import settings
from ..jobs import Job
from . import pipeline
from .base import Update

FRAME_PROMPT = (
    "These are key frames from one video, in order, each preceded by its timestamp. For every frame, "
    "describe what is shown that matters for understanding the video (slide content, diagram, chart, "
    "formula, code, medical image, product, action, person speaking) in one or two sentences, and copy "
    "any readable on-screen text that carries information (titles, bullet points, numbers, labels). "
    'Reply with only a JSON array: [{"time": "mm:ss", "shown": "...", "text": "..."}]. '
    'Use "" for text when there is none. Do not identify people by name unless their name is written on screen.'
)

MAX_TIMELINE_CHARS = 350_000  # about 90k tokens; longer timelines are condensed first


class ClaudeEngine:
    name = "claude"

    def __init__(self) -> None:
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is missing. Add it to the .env file and restart the app.")
        import anthropic

        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    # low-level ---------------------------------------------------------------
    def _ask(self, system: str, content: list[dict] | str, max_tokens: int = 4000) -> str:
        import anthropic

        try:
            with self.client.messages.stream(
                model=settings.claude_model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": content}],
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.AuthenticationError as exc:
            raise RuntimeError("Claude refused the API key. Check ANTHROPIC_API_KEY in the .env file.") from exc
        except anthropic.RateLimitError as exc:
            raise RuntimeError("Claude rate limit reached. Wait a minute and try again.") from exc
        except anthropic.APIError as exc:
            raise RuntimeError(f"Claude error: {str(exc)[:300]}") from exc
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")

    def _ask_json(self, system: str, content: list[dict] | str, max_tokens: int) -> Any:
        text = self._ask(system, content, max_tokens)
        try:
            return _parse_any_json(text)
        except (json.JSONDecodeError, ValueError):
            fixed = self._ask(
                "You repair broken JSON. Return only the corrected JSON, nothing else.", text, max_tokens
            )
            return _parse_any_json(fixed)

    # steps -------------------------------------------------------------------
    def _describe_frames(self, job: Job, frames: list[dict], update: Update, lo: float, hi: float) -> None:
        batches = pipeline.frame_batches(frames)
        for i, batch in enumerate(batches):
            content: list[dict] = []
            for f in batch:
                data = base64.b64encode((job.folder / "frames" / f["file"]).read_bytes()).decode()
                content.append({"type": "text", "text": f"Frame at {media.fmt_time(f['t'])}"})
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}})
            content.append({"type": "text", "text": "Describe the frames as instructed."})
            items = self._ask_json(FRAME_PROMPT, content, 3000)
            if isinstance(items, dict):
                items = items.get("frames", [])
            for f, item in zip(batch, items if isinstance(items, list) else []):
                if isinstance(item, dict):
                    f["shown"] = str(item.get("shown", ""))
                    f["text"] = str(item.get("text", ""))
            update("looking", lo + (hi - lo) * (i + 1) / max(len(batches), 1), f"{i + 1}/{len(batches)}")

    def _condense(self, text: str, update: Update) -> str:
        chunks = pipeline.chunk_text(text, 120_000)
        parts = []
        for i, chunk in enumerate(chunks):
            update("writing", 0.72 + 0.1 * i / len(chunks), "condensing")
            parts.append(
                self._ask(
                    "Condense this part of a video timeline into a shorter timeline. Keep every timestamp "
                    "for important moments, all numbers, names, definitions and on-screen text. Same format.",
                    chunk,
                    8000,
                )
            )
        return "\n".join(parts)

    # engine API ------------------------------------------------------------------
    def analyze(self, job: Job, update: Update) -> dict[str, Any]:
        media.require_tools()
        video = pipeline.ensure_video(job, update)
        duration = media.probe_duration(video)

        segments = pipeline.transcribe(job, video, duration, update, 0.12, 0.45)
        update("looking", 0.47, "")
        frames = pipeline.keyframes(job, video, duration)
        if frames:
            self._describe_frames(job, frames, update, 0.5, 0.7)

        timeline = pipeline.timeline_text(segments, frames, duration)
        (job.folder / "timeline.txt").write_text(timeline, encoding="utf-8")
        if len(timeline) > MAX_TIMELINE_CHARS:
            timeline = self._condense(timeline, update)

        update("writing", 0.82, "")
        system = (
            prompts.build_instructions(job.field, job.language, "timeline")
            + "\n\nJSON schema to follow:\n"
            + prompts.schema_text()
        )
        raw = self._ask_json(system, timeline, 16000)
        if not isinstance(raw, dict):
            raise RuntimeError("Claude did not return a result object.")
        result = prompts.normalize(raw, job.field)
        result["duration"] = result["duration"] or media.fmt_time(duration)
        return result

    def chat(self, job: Job, result: dict[str, Any], question: str) -> str:
        record = prompts.chat_context(result)
        tl = job.folder / "timeline.txt"
        if tl.exists():  # the raw transcript is more precise than the condensed record
            record += "\n\nFULL TRANSCRIPT AND FRAMES:\n" + tl.read_text(encoding="utf-8")[:300_000]
        history = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in job.chat[-10:])
        content = f"VIDEO RECORD:\n{record}\n\nEARLIER CONVERSATION:\n{history or '(none)'}\n\nQUESTION: {question}"
        return self._ask(prompts.chat_instructions(job.language), content, 2000).strip()


def _parse_any_json(text: str) -> Any:
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[4:] if t.lower().startswith("json") else t
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        a, b = t.find(open_c), t.rfind(close_c)
        if a != -1 and b > a:
            try:
                return json.loads(t[a : b + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("No JSON found in model reply")
