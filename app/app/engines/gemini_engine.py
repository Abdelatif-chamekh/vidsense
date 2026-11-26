"""Gemini engine: the model receives the whole video (pictures + sound) in one request.

YouTube links are passed as-is (public videos only), uploaded files go through the Gemini File API.
Models are tried best first (GEMINI_MODELS). A model that is busy (503) is skipped at once and
remembered for 10 minutes; a model this key cannot use is remembered for a day. Only when every
model is busy does VidSense wait and go round once more.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable

from .. import media, prompts
from ..config import settings
from ..jobs import Job
from .base import Update

ROUND_DELAYS = [0, 20]       # seconds to wait before each full round over all models
BUSY_MEMORY = 10 * 60        # skip a busy model for 10 minutes
UNUSABLE_MEMORY = 24 * 3600  # skip a model this key cannot use for a day

_health_lock = threading.Lock()


def _health_path():
    return settings.data_dir / "model_health.json"


def _load_health() -> dict[str, dict]:
    try:
        return json.loads(_health_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _mark(model: str, state: str) -> None:
    with _health_lock:
        h = _load_health()
        h[model] = {"state": state, "at": time.time()}
        _health_path().write_text(json.dumps(h), encoding="utf-8")


def ordered_models() -> list[str]:
    """Best model first, but models that recently failed go to the back (or are left out)."""
    h, now = _load_health(), time.time()
    fresh, busy = [], []
    for m in dict.fromkeys(settings.gemini_models):
        rec = h.get(m, {})
        age = now - rec.get("at", 0)
        if rec.get("state") == "unusable" and age < UNUSABLE_MEMORY:
            continue
        (busy if rec.get("state") == "busy" and age < BUSY_MEMORY else fresh).append(m)
    out = fresh + busy
    return out or list(dict.fromkeys(settings.gemini_models))

Notify = Callable[[str], None]


class GeminiEngine:
    name = "gemini"

    def __init__(self) -> None:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is missing. Add it to the .env file and restart the app.")
        from google import genai

        self.client = genai.Client(api_key=settings.gemini_api_key)
        self._plain_part = None
        self.used_model = ""

    # helpers ---------------------------------------------------------------
    def _video_part(self, job: Job, update: Update):
        from google.genai import types

        if job.source_kind == "youtube":
            return self._with_fps(types.FileData(file_uri=media.canonical_youtube_url(job.youtube_id)))

        path = job.folder / job.video_file
        update("fetching", 0.08, "upload")
        uploaded = self.client.files.upload(file=str(path))
        waited = 0
        while getattr(uploaded.state, "name", str(uploaded.state)) == "PROCESSING":
            time.sleep(4)
            waited += 4
            update("fetching", min(0.08 + waited / 600, 0.3), "processing")
            uploaded = self.client.files.get(name=uploaded.name)
        if getattr(uploaded.state, "name", str(uploaded.state)) != "ACTIVE":
            raise RuntimeError("Gemini could not process this video file.")
        return self._with_fps(types.FileData(file_uri=uploaded.uri, mime_type=uploaded.mime_type))

    def _with_fps(self, file_data, interval: float | None = None):
        """Ask Gemini to look at one frame every `interval` seconds (FRAME_INTERVAL, 1 s by default)."""
        from google.genai import types

        self._file_data = file_data
        self._interval = interval or settings.frame_interval
        self._plain_part = types.Part(file_data=file_data)
        fps = round(1 / self._interval, 4)
        return types.Part(file_data=file_data, video_metadata=types.VideoMetadata(fps=fps))

    def _call(self, contents: list, config, notify: Notify):
        """generate_content on the best available model; busy models are skipped at once."""
        last: Exception | None = None
        for rnd, delay in enumerate(ROUND_DELAYS):
            if delay:
                notify(f"All Gemini models are busy right now. Trying again in {delay} seconds.")
                time.sleep(delay)
            models = ordered_models()
            for i, model in enumerate(models):
                if i or rnd:
                    notify(f"Using {model}.")
                try:
                    resp = self.client.models.generate_content(model=model, contents=contents, config=config)
                    _mark(model, "ok")
                    self.used_model = model
                    return resp
                except Exception as exc:  # noqa: BLE001 - classified below
                    last = exc
                    kind = _classify(str(exc))
                    if kind == "busy":
                        _mark(model, "busy")
                        notify(f"{model} is busy. Switching to the next model.")
                        continue
                    if kind == "unusable":
                        _mark(model, "unusable")
                        continue
                    raise
        assert last is not None
        raise last

    def _generate_json(self, contents: list, notify: Notify, use_schema: bool = True) -> dict[str, Any]:
        from google.genai import types

        cfg: dict[str, Any] = {"response_mime_type": "application/json", "temperature": 0.3}
        if use_schema:
            cfg["response_json_schema"] = prompts.RESULT_SCHEMA
        try:
            resp = self._call(contents, types.GenerateContentConfig(**cfg), notify)
        except Exception as exc:
            msg = str(exc)
            low = msg.lower()
            if ("fps" in low or "video_metadata" in low or "videometadata" in low) and self._plain_part is not None:
                plain = [self._plain_part if getattr(c, "video_metadata", None) else c for c in contents]
                self._plain_part = None
                return self._generate_json(plain, notify, use_schema)
            if _too_long(low) and getattr(self, "_interval", 0) and self._interval < 10:
                # long video: look less often (1 s -> 5 s -> 10 s) so it fits in one request
                slower = 5.0 if self._interval < 5 else 10.0
                notify(f"This video is long: looking at 1 frame every {slower:g} seconds so it fits.")
                video = self._with_fps(self._file_data, slower)
                again = [video if getattr(c, "video_metadata", None) else c for c in contents]
                return self._generate_json(again, notify, use_schema)
            if use_schema and "schema" in low:  # older models: retry with the schema in the prompt
                return self._generate_json(contents + [f"JSON schema:\n{prompts.schema_text()}"], notify, use_schema=False)
            raise RuntimeError(_friendly(msg)) from exc
        text = resp.text or ""
        if not text.strip():
            raise RuntimeError("Gemini returned an empty answer. The video may be private, age-restricted or too long.")
        return prompts.parse_json(text)

    # engine API ------------------------------------------------------------
    def analyze(self, job: Job, update: Update) -> dict[str, Any]:
        video = self._video_part(job, update)
        update("writing", 0.45, "")

        def notify(text: str) -> None:
            job.notice = text
            update("writing", 0.45, "")

        instructions = prompts.build_instructions(job.field, job.language, "video")
        raw = self._generate_json([video, instructions], notify)
        job.notice = ""
        result = prompts.normalize(raw, job.field)
        result["model"] = self.used_model

        # For uploaded files, cut a still image at each visual moment so the UI can show it.
        if job.source_kind == "file" and job.video_file:
            frames_dir = job.folder / "frames"
            frames_dir.mkdir(exist_ok=True)
            for i, vm in enumerate(result["visual_moments"]):
                t = media.parse_time(vm.get("time", "0"))
                name = f"vm_{i:03d}.jpg"
                if media.grab_frame(job.folder / job.video_file, t, frames_dir / name):
                    job.frames.append({"t": t, "file": name})
        return result

    def chat(self, job: Job, result: dict[str, Any], question: str) -> str:
        from google.genai import types

        history = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in job.chat[-10:])
        prompt = (
            f"{prompts.chat_instructions(job.language)}\n\nVIDEO RECORD:\n{prompts.chat_context(result)}"
            f"\n\nEARLIER CONVERSATION:\n{history or '(none)'}\n\nQUESTION: {question}"
        )
        try:
            resp = self._call([prompt], types.GenerateContentConfig(temperature=0.2), lambda _t: None)
        except Exception as exc:
            raise RuntimeError(_friendly(str(exc))) from exc
        return (resp.text or "").strip()


def _too_long(low: str) -> bool:
    return any(s in low for s in ("exceeds the maximum number of tokens", "input token count", "too many tokens",
                                  "token limit", "context window", "payload size exceeds", "too long"))


def _classify(msg: str) -> str:
    low = msg.lower()
    if "limit: 0" in low or (("404" in low or "403" in low or "not supported" in low or "not available" in low)
                             and ("model" in low or "models/" in low)):
        return "unusable"  # this key cannot use this model (unknown name, not in the free tier, ...)
    if any(s in low for s in ("503", "unavailable", "high demand", "overloaded", "500 internal", "504", "deadline")):
        return "busy"
    if "429" in low or "resource_exhausted" in low or "rate limit" in low:
        return "quota" if "per day" in low or "daily" in low else "busy"
    return "other"


def _friendly(msg: str) -> str:
    low = msg.lower()
    kind = _classify(msg)
    if kind == "busy":
        return ("Google's Gemini servers are overloaded right now (error 503, on Google's side). "
                "VidSense tried every model twice. Wait a few minutes, then click Try again.")
    if kind == "quota":
        return "Your Gemini daily quota is used up (the free tier allows about 8 hours of YouTube video per day). Try again tomorrow."
    if "api key" in low or "api_key_invalid" in low or "401" in low or "unauthenticated" in low:
        return "Gemini refused the API key. Check GEMINI_API_KEY in the .env file."
    if kind == "unusable":
        return "None of the Gemini models in .env (GEMINI_MODELS) can be used with this API key."
    if "video" in low or "file_uri" in low or "youtube" in low:
        return f"Gemini could not open this video. It must be public (not private or unlisted). Details: {msg[:200]}"
    return f"Gemini error: {msg[:300]}"
