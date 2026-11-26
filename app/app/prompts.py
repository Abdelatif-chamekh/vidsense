"""Field profiles, the result schema, and prompt builders shared by every engine."""
from __future__ import annotations

import json
import re
from typing import Any

FIELDS: dict[str, dict[str, str]] = {
    "general": {
        "audience": "a curious viewer who wants to understand the video fast",
        "section_title": "Takeaways",
        "section_brief": "The most useful ideas to remember or apply, each with a one-line explanation.",
        "notes_style": "Clear study-style notes with headings and bullet points.",
    },
    "student": {
        "audience": "a university or high-school student revising for an exam",
        "section_title": "Exam essentials",
        "section_brief": (
            "Key definitions, formulas, dates and likely exam questions. Each item: the term or "
            "question as label, the precise answer as content."
        ),
        "notes_style": (
            "Revision notes: headings per topic, definitions in bold, worked examples kept, "
            "formulas written out in plain text."
        ),
    },
    "medical": {
        "audience": "a medical student or health professional studying a lecture or procedure",
        "section_title": "Clinical points",
        "section_brief": (
            "Medical terms with definitions, mechanisms, signs and symptoms, investigations, "
            "treatments and doses exactly as stated in the video, and clinical pearls. Never add "
            "doses or treatments that the video does not state."
        ),
        "notes_style": (
            "Structured medical notes (definition, causes, mechanism, presentation, diagnosis, "
            "management) where the content allows. Describe any image shown (X-ray, scan, slide, "
            "anatomy diagram) precisely."
        ),
    },
    "business": {
        "audience": "a manager or entrepreneur who needs the decisions and numbers",
        "section_title": "Decisions and actions",
        "section_brief": (
            "Decisions, action items (with owner if named), deadlines, key numbers and metrics, "
            "risks. Each item: a short label and the detail."
        ),
        "notes_style": "Executive notes: context, main points, numbers, recommendations, next steps.",
    },
}

LANGUAGES = {
    "auto": "the same language as the video",
    "en": "English",
    "fr": "French",
    "ar": "Modern Standard Arabic",
}

# JSON schema of a result. Gemini receives it as response_json_schema; Claude receives it in the prompt.
RESULT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "video_language": {"type": "string"},
        "duration": {"type": "string", "description": "mm:ss or hh:mm:ss"},
        "summary": {"type": "string", "description": "4-6 sentences"},
        "key_points": {"type": "array", "items": {"type": "string"}},
        "chapters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "start": {"type": "string", "description": "mm:ss"},
                    "title": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["start", "title", "summary"],
            },
        },
        "notes_markdown": {"type": "string"},
        "visual_moments": {
            "type": "array",
            "description": "Moments where something important is SHOWN: slides, diagrams, code, demos, images.",
            "items": {
                "type": "object",
                "properties": {
                    "time": {"type": "string", "description": "mm:ss"},
                    "description": {"type": "string"},
                    "on_screen_text": {"type": "string"},
                },
                "required": ["time", "description", "on_screen_text"],
            },
        },
        "field_section": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"label": {"type": "string"}, "content": {"type": "string"}},
                        "required": ["label", "content"],
                    },
                },
            },
            "required": ["title", "items"],
        },
        "flashcards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"front": {"type": "string"}, "back": {"type": "string"}},
                "required": ["front", "back"],
            },
        },
        "quiz": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "options": {"type": "array", "items": {"type": "string"}},
                    "answer_index": {"type": "integer"},
                    "explanation": {"type": "string"},
                    "time": {"type": "string", "description": "mm:ss where the answer is in the video"},
                },
                "required": ["question", "options", "answer_index", "explanation", "time"],
            },
        },
        "timeline": {
            "type": "array",
            "description": "Dense log of the whole video, one entry every 20-60 seconds, used later to answer questions.",
            "items": {
                "type": "object",
                "properties": {
                    "time": {"type": "string"},
                    "said": {"type": "string"},
                    "shown": {"type": "string"},
                },
                "required": ["time", "said", "shown"],
            },
        },
        "limitations": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Anything you could not see, hear or verify.",
        },
    },
    "required": [
        "title", "summary", "key_points", "chapters", "notes_markdown", "visual_moments",
        "field_section", "flashcards", "quiz", "timeline", "limitations",
    ],
}


def build_instructions(field: str, language: str, source_kind: str) -> str:
    """Main instruction for turning a video (or its extracted timeline) into a result."""
    f = FIELDS.get(field, FIELDS["general"])
    lang = LANGUAGES.get(language, LANGUAGES["auto"])
    source = {
        "video": "You are given the video itself: use BOTH what is said and what is shown on screen.",
        "timeline": (
            "You are given an extracted timeline of the video: the speech transcript with timestamps "
            "and descriptions of key frames (what is shown on screen, with any text read from it). "
            "Treat both as the video."
        ),
    }[source_kind]
    return f"""You are VidSense, an assistant that turns videos into accurate learning and work material.
{source}

Reader: {f['audience']}.
Write every text field in {lang}. Keep technical terms, names and numbers exactly as in the video.

Produce one JSON object that follows the schema. Rules:
- Base everything on the video only. If something is unclear or inaudible, say so in "limitations" instead of guessing.
- Timestamps are mm:ss (or hh:mm:ss past one hour) and must point to the real moment in the video.
- chapters: cover the whole video in order, 3 to 12 chapters depending on length.
- notes_markdown: {f['notes_style']} Use Markdown headings (##) and lists. Include information that is only shown on screen.
- visual_moments: up to 15 moments where something important is shown (slide, diagram, formula, code, chart, demo, image). Copy the on-screen text when it matters; use "" if there is none.
- field_section: title "{f['section_title']}" (translated to the output language). {f['section_brief']} 5 to 15 items.
- flashcards: 8 to 15 cards, question on the front, short exact answer on the back.
- quiz: 5 to 10 multiple-choice questions, 4 options each, exactly one correct; answer_index is 0-based; give the time where the answer appears.
- timeline: a dense log of the whole video so later questions can be answered without watching again.
- Return only the JSON object, with no text before or after it."""


def schema_text() -> str:
    return json.dumps(RESULT_SCHEMA, ensure_ascii=False)


def chat_instructions(language: str) -> str:
    lang = LANGUAGES.get(language, LANGUAGES["auto"])
    return (
        "You answer questions about one video, using only the video record you are given "
        "(timeline of what was said and shown, notes and chapters). Cite timestamps like [12:34] for "
        "each fact. If the record does not contain the answer, say that the video does not cover it. "
        f"Answer in the language of the question; if unsure, use {lang}. Be concise."
    )


def chat_context(result: dict[str, Any]) -> str:
    parts = [f"TITLE: {result.get('title', '')}", f"SUMMARY: {result.get('summary', '')}", "CHAPTERS:"]
    for c in result.get("chapters", []):
        parts.append(f"[{c.get('start')}] {c.get('title')}: {c.get('summary')}")
    parts.append("TIMELINE:")
    for t in result.get("timeline", []):
        parts.append(f"[{t.get('time')}] said: {t.get('said')} | shown: {t.get('shown')}")
    parts.append("VISUAL MOMENTS:")
    for v in result.get("visual_moments", []):
        parts.append(f"[{v.get('time')}] {v.get('description')} | text: {v.get('on_screen_text')}")
    parts.append("NOTES:\n" + str(result.get("notes_markdown", "")))
    return "\n".join(parts)


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_json(text: str) -> dict[str, Any]:
    """Parse a model reply into a dict, tolerating code fences or stray text around the object."""
    cleaned = _FENCE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise
        return json.loads(cleaned[start : end + 1])


def normalize(result: dict[str, Any], field: str) -> dict[str, Any]:
    """Fill missing keys and fix obvious shape problems so the front-end can trust the data."""
    out: dict[str, Any] = {
        "title": str(result.get("title") or "Untitled video"),
        "video_language": str(result.get("video_language") or ""),
        "duration": str(result.get("duration") or ""),
        "summary": str(result.get("summary") or ""),
        "key_points": [str(x) for x in result.get("key_points") or []],
        "chapters": [c for c in result.get("chapters") or [] if isinstance(c, dict)],
        "notes_markdown": str(result.get("notes_markdown") or ""),
        "visual_moments": [v for v in result.get("visual_moments") or [] if isinstance(v, dict)],
        "field_section": result.get("field_section") or {"title": FIELDS[field]["section_title"], "items": []},
        "flashcards": [c for c in result.get("flashcards") or [] if isinstance(c, dict)],
        "quiz": [],
        "timeline": [t for t in result.get("timeline") or [] if isinstance(t, dict)],
        "limitations": [str(x) for x in result.get("limitations") or []],
    }
    for q in result.get("quiz") or []:
        if not isinstance(q, dict):
            continue
        opts = [str(o) for o in q.get("options") or []]
        try:
            idx = int(q.get("answer_index", 0))
        except (TypeError, ValueError):
            idx = 0
        if len(opts) >= 2 and 0 <= idx < len(opts):
            out["quiz"].append({**q, "options": opts, "answer_index": idx})
    return out
