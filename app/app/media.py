"""Video helpers built on ffmpeg / ffprobe / yt-dlp."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .config import settings

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "music.youtube.com"}
_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


class MediaError(RuntimeError):
    pass


def youtube_id(url: str) -> str | None:
    """Return the 11-character video id of a YouTube link, or None if it is not one."""
    try:
        u = urlparse(url.strip())
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    if host not in YOUTUBE_HOSTS:
        return None
    if host == "youtu.be":
        vid = u.path.lstrip("/").split("/")[0]
    elif u.path == "/watch":
        vid = parse_qs(u.query).get("v", [""])[0]
    else:
        m = re.match(r"^/(?:shorts|embed|live|v)/([^/?#]+)", u.path)
        vid = m.group(1) if m else ""
    return vid if _ID.match(vid or "") else None


def canonical_youtube_url(vid: str) -> str:
    return f"https://www.youtube.com/watch?v={vid}"


def require_tools() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise MediaError(f"{tool} is not installed or not on PATH. Install ffmpeg and restart the app.")


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=False,
    )
    try:
        return float(json.loads(out.stdout)["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError):
        raise MediaError("Could not read the video. The file may be damaged or in an unsupported format.")


def has_audio(path: Path) -> bool:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=False,
    )
    return bool(out.stdout.strip())


def extract_audio(video: Path, dest: Path) -> Path:
    """16 kHz mono WAV, the format Whisper expects."""
    run = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(dest)],
        capture_output=True, text=True, check=False,
    )
    if run.returncode != 0:
        raise MediaError(f"Audio extraction failed: {run.stderr.strip()[:300]}")
    return dest


def extract_keyframes(video: Path, out_dir: Path, duration: float) -> list[dict]:
    """Check the picture every FRAME_INTERVAL seconds (1 s by default) and keep a frame when it changed
    (new slide, new line of code...), plus at least one every MAX_FRAME_GAP seconds.
    Returns [{"t": seconds, "file": name}], at most MAX_FRAMES, evenly thinned out if needed."""
    out_dir.mkdir(parents=True, exist_ok=True)
    step = settings.frame_interval
    gap = max(step, settings.max_frame_gap)
    thr = settings.change_threshold
    # fps filter first: one frame per step, so "scene" compares pictures one step apart
    select = (
        f"isnan(prev_selected_t)+gte(t-prev_selected_t\\,{gap - 0.02:.2f})"
        f"+gt(scene\\,{thr})"
    )
    vf = f"fps=1/{step:g},select='{select}',scale={settings.frame_width}:-2,showinfo"
    run = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-i", str(video), "-vf", vf, "-fps_mode", "vfr",
         "-q:v", "4", str(out_dir / "f_%05d.jpg")],
        capture_output=True, text=True, check=False,
    )
    if run.returncode != 0:
        raise MediaError(f"Frame extraction failed: {run.stderr.strip()[-300:]}")
    times = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", run.stderr)]
    files = sorted(out_dir.glob("f_*.jpg"))
    frames = [{"t": t, "file": f.name} for t, f in zip(times, files)]
    cap = max(4, settings.max_frames)
    if len(frames) > cap:
        keep = {int(i * len(frames) / cap) for i in range(cap)}
        for i, fr in enumerate(frames):
            if i not in keep:
                (out_dir / fr["file"]).unlink(missing_ok=True)
        frames = [fr for i, fr in enumerate(frames) if i in keep]
    return frames


def grab_frame(video: Path, t: float, dest: Path) -> bool:
    if not shutil.which("ffmpeg"):
        return False
    run = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, t):.2f}", "-i", str(video), "-frames:v", "1",
         "-vf", f"scale={settings.frame_width}:-2", "-q:v", "4", str(dest)],
        capture_output=True, text=True, check=False,
    )
    return run.returncode == 0 and dest.exists()


def download_youtube(url: str, dest_dir: Path) -> Path:
    """Only used when ALLOW_YOUTUBE_DOWNLOAD=true (personal use / testing)."""
    try:
        import yt_dlp  # noqa: PLC0415
    except ImportError as exc:
        raise MediaError("yt-dlp is not installed.") from exc
    opts = {
        "format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(dest_dir / "video.%(ext)s"),
        "quiet": True,
        "noprogress": True,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
    except Exception as exc:  # yt-dlp raises many types
        raise MediaError(f"Could not download the video: {exc}") from exc
    found = sorted(dest_dir.glob("video.*"))
    if not found:
        raise MediaError("Download finished but no video file was found.")
    return found[0]


def fmt_time(seconds: float) -> str:
    s = int(round(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


def parse_time(value: str) -> float:
    """'1:02:03', '12:34' or '75' -> seconds. Returns 0 for anything unreadable."""
    try:
        parts = [float(p) for p in str(value).strip().split(":")]
    except ValueError:
        return 0.0
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total
