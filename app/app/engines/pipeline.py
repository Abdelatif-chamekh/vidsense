"""Shared "turn a video into text" steps for engines that cannot watch video directly.

video file -> audio -> Whisper transcript (what is SAID)
           -> key frames -> vision model descriptions (what is SHOWN)
           -> one timeline sorted by time
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from .. import media
from ..config import settings
from ..jobs import Job
from .base import Update

_whisper_lock = threading.Lock()
_whisper_model = None


def ensure_video(job: Job, update: Update) -> Path:
    if job.video_file:
        return job.folder / job.video_file
    if job.source_kind == "youtube":
        if not settings.allow_youtube_download:
            raise RuntimeError(
                "This engine needs the video file, and downloading from YouTube is turned off "
                "(ALLOW_YOUTUBE_DOWNLOAD=false). Use the Gemini engine for YouTube links, or upload the file."
            )
        update("fetching", 0.05, "download")
        path = media.download_youtube(media.canonical_youtube_url(job.youtube_id), job.folder)
        job.video_file = path.name
        return path
    raise RuntimeError("No video file for this job.")


def _model():
    global _whisper_model
    with _whisper_lock:
        if _whisper_model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise RuntimeError("faster-whisper is not installed: pip install faster-whisper") from exc
            compute = "int8" if settings.whisper_device == "cpu" else "float16"
            _whisper_model = WhisperModel(settings.whisper_model, device=settings.whisper_device, compute_type=compute)
        return _whisper_model


def transcribe(job: Job, video: Path, duration: float, update: Update, lo: float, hi: float) -> list[dict]:
    """Return [{"start": s, "end": s, "text": str}] and the detected language in job.message."""
    if not media.has_audio(video):
        return []
    wav = media.extract_audio(video, job.folder / "audio.wav")
    update("listening", lo, "model")
    segments, info = _model().transcribe(str(wav), vad_filter=True, beam_size=1)
    out: list[dict] = []
    for seg in segments:
        out.append({"start": seg.start, "end": seg.end, "text": seg.text.strip()})
        if duration:
            update("listening", lo + (hi - lo) * min(seg.end / duration, 1), info.language or "")
    wav.unlink(missing_ok=True)
    return out


def keyframes(job: Job, video: Path, duration: float) -> list[dict]:
    frames = media.extract_keyframes(video, job.folder / "frames", duration)
    job.frames = [{"t": round(f["t"], 2), "file": f["file"]} for f in frames]
    return job.frames


def timeline_text(segments: list[dict], frames: list[dict], duration: float) -> str:
    """Merge speech and frame descriptions into one chronological record."""
    events: list[tuple[float, int, str]] = []
    for s in segments:
        events.append((s["start"], 1, f"[{media.fmt_time(s['start'])}] SAID: {s['text']}"))
    for f in frames:
        desc = f.get("shown", "").strip()
        txt = f.get("text", "").strip()
        if desc or txt:
            line = f"[{media.fmt_time(f['t'])}] SHOWN: {desc}"
            if txt:
                line += f" | ON-SCREEN TEXT: {txt}"
            events.append((f["t"], 0, line))
    events.sort(key=lambda e: (e[0], e[1]))
    head = f"VIDEO DURATION: {media.fmt_time(duration)}\n"
    if not segments:
        head += "NOTE: no speech was detected in this video.\n"
    return head + "\n".join(e[2] for e in events)


def chunk_text(text: str, size: int) -> list[str]:
    lines, chunks, cur, n = text.splitlines(), [], [], 0
    for line in lines:
        if n + len(line) > size and cur:
            chunks.append("\n".join(cur))
            cur, n = [], 0
        cur.append(line)
        n += len(line) + 1
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def frame_batches(frames: list[dict], size: int = 8) -> list[list[dict[str, Any]]]:
    return [frames[i : i + size] for i in range(0, len(frames), size)]
