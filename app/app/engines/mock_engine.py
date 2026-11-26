"""Test engine: runs the real video steps (duration, key frames) but writes sample text instead of
calling an AI. Lets you try the whole app, and run the tests, without any API key."""
from __future__ import annotations

import time
from typing import Any

from .. import media, prompts
from ..jobs import Job
from . import pipeline
from .base import Update


class MockEngine:
    name = "mock"

    def analyze(self, job: Job, update: Update) -> dict[str, Any]:
        duration = 600.0
        if job.source_kind == "file" and job.video_file:
            media.require_tools()
            video = job.folder / job.video_file
            duration = media.probe_duration(video)
            update("listening", 0.25, "")
            time.sleep(0.6)
            update("looking", 0.5, "")
            pipeline.keyframes(job, video, duration)
        else:
            for step, p in (("listening", 0.25), ("looking", 0.5)):
                update(step, p, "")
                time.sleep(0.6)
        update("writing", 0.8, "")
        time.sleep(0.6)

        n = 5
        starts = [duration * i / n for i in range(n)]
        topics = ["Introduction", "Core idea", "Worked example", "Common mistakes", "Summary and next steps"]
        f = prompts.FIELDS.get(job.field, prompts.FIELDS["general"])
        frames = job.frames or [{"t": s + 5, "file": ""} for s in starts]
        raw = {
            "title": "Sample analysis (test mode)",
            "video_language": "en",
            "duration": media.fmt_time(duration),
            "summary": (
                "This is sample output from test mode, so no AI has looked at the video yet. "
                "The structure is exactly what a real analysis returns: chapters, notes, visual moments, "
                "flashcards and a quiz, all linked to timestamps. Add a Gemini or Claude API key in the "
                ".env file to get real results."
            ),
            "key_points": [
                "Every result is tied to moments in the video.",
                "What is shown on screen is captured, not only what is said.",
                "Output adapts to the chosen field: student, medical, business or general.",
            ],
            "chapters": [
                {"start": media.fmt_time(s), "title": t, "summary": f"Sample summary of the part about {t.lower()}."}
                for s, t in zip(starts, topics)
            ],
            "notes_markdown": "\n\n".join(
                f"## {t}\n- Main idea of this part, at [{media.fmt_time(s)}]\n- **Key term**: its definition\n- A supporting detail"
                for s, t in zip(starts, topics)
            ),
            "visual_moments": [
                {"time": media.fmt_time(fr["t"]), "description": f"Key frame {i + 1} captured from the video.",
                 "on_screen_text": "Text read from the screen appears here." if i % 2 == 0 else ""}
                for i, fr in enumerate(frames[:12])
            ],
            "field_section": {
                "title": f["section_title"],
                "items": [{"label": f"Item {i + 1}", "content": "Sample content for this field."} for i in range(5)],
            },
            "flashcards": [
                {"front": f"Sample question {i + 1}?", "back": f"Sample answer {i + 1}."} for i in range(8)
            ],
            "quiz": [
                {
                    "question": f"Sample quiz question {i + 1}: which option is correct?",
                    "options": ["Option A", "Option B", "Option C", "Option D"],
                    "answer_index": i % 4,
                    "explanation": "In a real analysis this explains why, with the moment in the video.",
                    "time": media.fmt_time(starts[i % n] + 10),
                }
                for i in range(5)
            ],
            "timeline": [
                {"time": media.fmt_time(s), "said": f"Speech about {t.lower()}.", "shown": "Frame description."}
                for s, t in zip(starts, topics)
            ],
            "limitations": ["Test mode: no AI was used, so this content is not about your video."],
        }
        return prompts.normalize(raw, job.field)

    def chat(self, job: Job, result: dict[str, Any], question: str) -> str:
        first = result.get("chapters", [{}])[0].get("start", "00:00")
        return (
            f"Test mode answer to: “{question}”. With a real engine, the answer would come from the "
            f"video's timeline and cite moments like [{first}]."
        )
