#!/usr/bin/env python3
"""VidSense skill helper: turn a video into things Claude can read.

  check                         what this machine can do (ffmpeg, Whisper, yt-dlp, internet)
  init TITLE --source S         create a folder for this video in the VidSense library, print its path
  list                          videos already analyzed in the library
  fetch URL --out DIR           download a YouTube video (needs yt-dlp + internet)
  frames VIDEO --out DIR        check the picture every second, keep frames that changed, make contact sheets
  install-whisper               pip install faster-whisper
  transcribe VIDEO --out DIR    speech -> transcript.json / transcript.txt with timestamps (Whisper)
  subs FILE --out DIR           .srt / .vtt / pasted YouTube transcript -> transcript.json / transcript.txt
  record DIR                    merge meta + transcript + frame notes + analysis into record.json and timeline.txt
  chunks DIR                    record -> rag_chunks.jsonl (time-stamped passages for a search / RAG system)
  check-dataset FILE --record DIR [--split 0.2]   validate a JSONL dataset; optional leak-free train/test split
  cleanup DIR                   delete the downloaded video file (keeps the analysis)

Exit codes: 0 ok, 2 bad input, 3 a needed tool is missing (the message says what to do instead).
Made by AlgerixLabs (www.algerixlabs.com).
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path


def fmt(sec: float) -> str:
    s = int(round(sec))
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def die(msg: str, code: int = 2) -> None:
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
    sys.exit(code)


def has(mod: str) -> bool:
    return importlib.util.find_spec(mod) is not None


def reachable(url: str) -> bool:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "vidsense-skill"})
        urllib.request.urlopen(req, timeout=5)
        return True
    except urllib.error.HTTPError as e:  # the server answered, so the network path exists
        return e.code < 500 and e.code not in (403, 407)
    except Exception:
        return False


def duration(video: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        die(f"Cannot read {video}. Is it a video file?")
        return 0.0


# ---------------------------------------------------------------- check
def cmd_check(_a) -> None:
    info = {
        "ffmpeg": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
        "pillow": has("PIL"),
        "faster_whisper": has("faster_whisper"),
        "openai_whisper": has("whisper"),
        "yt_dlp": has("yt_dlp") or bool(shutil.which("yt-dlp")),
        "internet": {
            "pypi": reachable("https://pypi.org/simple/faster-whisper/"),
            "huggingface": reachable("https://huggingface.co/api/models/Systran/faster-whisper-small"),
            "youtube": reachable("https://www.youtube.com/"),
        },
    }
    net = info["internet"]
    cached = any((Path.home() / ".cache").glob("huggingface/hub/models--*whisper*")) or \
        any((Path.home() / ".cache" / "whisper").glob("*.pt"))
    installed = info["faster_whisper"] or info["openai_whisper"]
    if installed and (net["huggingface"] or cached):
        info["speech_to_text"] = "ready"
    elif net["pypi"] and net["huggingface"]:
        info["speech_to_text"] = "installable"   # run install-whisper (ask the user first)
    else:
        info["speech_to_text"] = "unavailable"   # ask for subtitles / YouTube transcript, or pictures only
    info["youtube_download"] = "ready" if info["yt_dlp"] and net["youtube"] else (
        "installable" if net["youtube"] and net["pypi"] else "unavailable")
    print(json.dumps(info, indent=1))


# ---------------------------------------------------------------- fetch
def cmd_fetch(a) -> None:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        import yt_dlp
    except ImportError:
        die("yt-dlp is not installed (pip install yt-dlp). Otherwise ask the user to upload the video file.", 3)
    opts = {"format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]/b", "merge_output_format": "mp4",
            "outtmpl": str(out / "video.%(ext)s"), "quiet": True, "noprogress": True, "noplaylist": True,
            "writesubtitles": True, "writeautomaticsub": True, "subtitleslangs": ["en", "fr", "ar", ".*orig"],
            "subtitlesformat": "vtt"}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            meta = ydl.extract_info(a.url, download=True)
    except Exception as e:  # noqa: BLE001
        die(f"Download failed: {e}. Ask the user to upload the video file instead.", 3)
    video = next(iter(sorted(out.glob("video.*mp4")) or sorted(out.glob("video.*"))), None)
    subs = sorted(str(p) for p in out.glob("video.*.vtt"))
    print(json.dumps({"ok": True, "video": str(video), "title": meta.get("title"), "duration": meta.get("duration"),
                      "subtitles": subs}, ensure_ascii=False))


# ---------------------------------------------------------------- frames
def cmd_frames(a) -> None:
    if not shutil.which("ffmpeg"):
        die("ffmpeg is not installed. Install it (apt install ffmpeg / brew install ffmpeg / winget install Gyan.FFmpeg).", 3)
    video, out = Path(a.video), Path(a.out)
    if not video.exists():
        die(f"No such file: {video}")
    fdir = out / "frames"
    fdir.mkdir(parents=True, exist_ok=True)
    for old in fdir.glob("f_*.jpg"):
        old.unlink()
    dur = duration(video)
    step, gap = max(0.5, a.interval), max(a.interval, a.max_gap)
    select = f"isnan(prev_selected_t)+gte(t-prev_selected_t\\,{gap - 0.02:.2f})+gt(scene\\,{a.threshold})"
    vf = f"fps=1/{step:g},select='{select}',scale={a.width}:-2,showinfo"
    run = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-i", str(video), "-vf", vf, "-fps_mode", "vfr",
                          "-q:v", "4", str(fdir / "f_%05d.jpg")], capture_output=True, text=True)
    if run.returncode != 0:
        die("ffmpeg failed: " + run.stderr.strip()[-400:])
    times = [float(t) for t in re.findall(r"pts_time:([0-9.]+)", run.stderr)]
    frames = [{"t": round(t, 2), "time": fmt(t), "file": f"frames/{f.name}"}
              for t, f in zip(times, sorted(fdir.glob("f_*.jpg")))]
    if len(frames) > a.max_frames:  # thin out evenly
        keep = {int(i * len(frames) / a.max_frames) for i in range(a.max_frames)}
        for i, fr in enumerate(frames):
            if i not in keep:
                (out / fr["file"]).unlink(missing_ok=True)
        frames = [fr for i, fr in enumerate(frames) if i in keep]

    sheets = []
    if a.sheet > 1 and has("PIL"):
        sheets = make_sheets(out, frames, a.sheet)
    (out / "frames.json").write_text(json.dumps({"duration": dur, "frames": frames, "sheets": sheets}, indent=1))
    print(json.dumps({"ok": True, "duration": fmt(dur), "frames": len(frames), "sheets": sheets,
                      "look_at": sheets or [str(out / f["file"]) for f in frames]}, ensure_ascii=False))


def make_sheets(out: Path, frames: list[dict], per: int) -> list[str]:
    """Grids of `per` frames with the timestamp printed on each, so Claude can look at many frames at once."""
    from PIL import Image, ImageDraw, ImageFont

    sdir = out / "sheets"
    sdir.mkdir(exist_ok=True)
    for old in sdir.glob("*.jpg"):
        old.unlink()
    cols = 3 if per >= 3 else per
    paths = []
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    for n in range(0, len(frames), per):
        group = frames[n : n + per]
        imgs = [Image.open(out / f["file"]).convert("RGB") for f in group]
        w = 512
        hs = [int(im.height * w / im.width) for im in imgs]
        h = max(hs)
        rows = (len(imgs) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * w + (cols + 1) * 6, rows * (h + 6) + 6), "white")
        d = ImageDraw.Draw(sheet)
        for i, (im, f) in enumerate(zip(imgs, group)):
            x, y = 6 + (i % cols) * (w + 6), 6 + (i // cols) * (h + 6)
            sheet.paste(im.resize((w, int(im.height * w / im.width))), (x, y))
            label = f" {f['time']} "
            box = d.textbbox((x + 6, y + 6), label, font=font)
            d.rectangle(box, fill="black")
            d.text((x + 6, y + 6), label, fill="yellow", font=font)
        p = sdir / f"sheet_{n // per + 1:03d}.jpg"
        sheet.save(p, quality=85)
        paths.append(str(p))
    return paths


# ---------------------------------------------------------------- whisper
def cmd_install_whisper(_a) -> None:
    base = [sys.executable, "-m", "pip", "install", "-q", "faster-whisper"]
    run = subprocess.run(base, capture_output=True, text=True)
    if run.returncode != 0 and "externally-managed" in (run.stderr + run.stdout):
        run = subprocess.run(base + ["--break-system-packages"], capture_output=True, text=True)
    if run.returncode != 0:
        die("Could not install faster-whisper: " + (run.stderr or run.stdout).strip()[-400:], 3)
    print(json.dumps({"ok": True, "installed": "faster-whisper"}))


def cmd_transcribe(a) -> None:
    video, out = Path(a.video), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if not shutil.which("ffmpeg"):
        die("ffmpeg is not installed, so the sound cannot be read.", 3)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                            "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    if not probe.stdout.strip():
        write_transcript(out, [], "none")
        print(json.dumps({"ok": True, "segments": 0, "note": "This video has no sound track."}))
        return
    wav = out / "audio.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(wav)], check=True)
    segs, lang = [], ""
    try:
        if has("faster_whisper"):
            from faster_whisper import WhisperModel

            model = WhisperModel(a.model, device="auto", compute_type="int8")
            it, info = model.transcribe(str(wav), vad_filter=True, beam_size=1,
                                        language=None if a.language == "auto" else a.language)
            segs = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in it]
            lang = info.language
        elif has("whisper"):
            import whisper

            res = whisper.load_model(a.model).transcribe(str(wav), language=None if a.language == "auto" else a.language)
            segs = [{"start": s["start"], "end": s["end"], "text": s["text"].strip()} for s in res["segments"]]
            lang = res.get("language", "")
        else:
            die("Whisper is not installed. Run `install-whisper` (needs internet), or ask the user for subtitles "
                "or the YouTube transcript, or continue with pictures only.", 3)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001 - usually the model download is blocked
        die(f"Whisper could not run ({str(e)[:200]}). The model download is probably blocked here. Ask the user for "
            "subtitles or the YouTube transcript, or continue with pictures only.", 3)
    finally:
        wav.unlink(missing_ok=True)
    write_transcript(out, segs, lang)
    print(json.dumps({"ok": True, "segments": len(segs), "language": lang, "file": str(out / "transcript.txt")}))


# ---------------------------------------------------------------- subtitles / pasted transcript
TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?")


def to_sec(m: re.Match) -> float:
    h, mnt, s, ms = m.groups()
    return int(h or 0) * 3600 + int(mnt) * 60 + int(s) + (int(ms) / 1000 if ms else 0)


def cmd_subs(a) -> None:
    src = Path(a.file)
    if not src.exists():
        die(f"No such file: {src}")
    text = src.read_text(encoding="utf-8-sig", errors="replace")
    segs: list[dict] = []
    if "-->" in text:  # SRT / VTT
        for block in re.split(r"\n\s*\n", text):
            lines = [l.strip() for l in block.strip().splitlines()]
            for i, l in enumerate(lines):
                if "-->" in l:
                    a_, b_ = l.split("-->")[:2]
                    ma, mb = TS.search(a_), TS.search(b_)
                    body = re.sub(r"<[^>]+>", "", " ".join(lines[i + 1 :])).strip()
                    if ma and body:
                        segs.append({"start": to_sec(ma), "end": to_sec(mb) if mb else to_sec(ma), "text": body})
                    break
        # automatic YouTube captions repeat lines: drop consecutive duplicates
        dedup = []
        for s in segs:
            if not dedup or s["text"] != dedup[-1]["text"]:
                dedup.append(s)
        segs = dedup
    else:  # text copied from YouTube's "Show transcript": "0:00" line then text, or "0:00 text"
        cur = None
        for raw in text.splitlines():
            l = raw.strip()
            if not l:
                continue
            m = re.fullmatch(r"((?:\d+:)?\d{1,2}:\d{2})\s*(.*)", l)
            if m:
                cur = {"start": to_sec(TS.match(m.group(1))), "text": m.group(2).strip()}
                segs.append(cur)
            elif cur is not None:
                cur["text"] = (cur["text"] + " " + l).strip()
        for i, s in enumerate(segs):
            s["end"] = segs[i + 1]["start"] if i + 1 < len(segs) else s["start"] + 5
        segs = [s for s in segs if s["text"]]
    if not segs:
        die("No timed lines found. Expected an .srt/.vtt file or text copied from YouTube's 'Show transcript'.")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write_transcript(out, segs, "")
    print(json.dumps({"ok": True, "segments": len(segs), "file": str(out / "transcript.txt")}))


def write_transcript(out: Path, segs: list[dict], lang: str) -> None:
    (out / "transcript.json").write_text(json.dumps({"language": lang, "segments": segs}, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    (out / "transcript.txt").write_text("\n".join(f"[{fmt(s['start'])}] {s['text']}" for s in segs), encoding="utf-8")


# ---------------------------------------------------------------- library
def library_root(arg: str | None) -> Path:
    if arg:
        return Path(arg).expanduser()
    if os.environ.get("VIDSENSE_LIBRARY"):
        return Path(os.environ["VIDSENSE_LIBRARY"]).expanduser()
    docs = Path.home() / "Documents"
    return (docs if docs.is_dir() else Path.cwd()) / "VidSense"


def slugify(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return s[:50] or "video"


def cmd_init(a) -> None:
    root = library_root(a.library)
    folder = root / f"{dt.date.today():%Y-%m-%d}_{slugify(a.title)}"
    n = 2
    while folder.exists() and not a.reuse:
        folder = root / f"{dt.date.today():%Y-%m-%d}_{slugify(a.title)}-{n}"
        n += 1
    folder.mkdir(parents=True, exist_ok=True)
    meta = {"title": a.title, "source": a.source or "", "source_kind": a.kind, "license": a.license,
            "keep_video": bool(a.keep_video), "created": dt.datetime.now().isoformat(timespec="seconds")}
    mp = folder / "meta.json"
    if mp.exists():
        meta = {**json.loads(mp.read_text(encoding="utf-8")), **{k: v for k, v in meta.items() if v not in ("", None)}}
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"ok": True, "folder": str(folder), "library": str(root)}, ensure_ascii=False))


OUTPUT_FILES = ["summary.md", "notes.md", "tasks.md", "presentation.md", "study.md", "anki.csv",
                "rag_chunks.jsonl", "dataset_eval.jsonl", "dataset_sft.jsonl"]


def cmd_list(a) -> None:
    root = library_root(a.library)
    rows = []
    for meta in sorted(root.glob("*/meta.json")):
        m = json.loads(meta.read_text(encoding="utf-8"))
        rec = meta.parent / "record.json"
        dur = json.loads(rec.read_text(encoding="utf-8")).get("meta", {}).get("duration") if rec.exists() else None
        rows.append({"folder": str(meta.parent), "title": m.get("title"), "created": m.get("created"),
                     "duration": fmt(dur) if dur else None, "analyzed": rec.exists(),
                     "outputs": [f for f in OUTPUT_FILES if (meta.parent / f).exists()]})
    print(json.dumps({"library": str(root), "videos": rows}, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- record
def _load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def cmd_record(a) -> None:
    out = Path(a.dir)
    meta = _load(out / "meta.json", {})
    trans = _load(out / "transcript.json", {"segments": []})
    frames = _load(out / "frames.json", {"frames": [], "duration": None})
    notes = _load(out / "frame_notes.json", [])
    analysis = _load(out / "analysis.json", {})
    if not trans["segments"] and not notes:
        die("Nothing to merge yet: run transcribe/subs and write frame_notes.json first.")
    dur = frames.get("duration") or meta.get("duration") or max([s["end"] for s in trans["segments"]] or [0])
    meta["duration"] = dur
    meta.setdefault("language", trans.get("language", ""))

    # attach each note to the nearest extracted frame (so outputs can reuse the picture)
    fr = frames.get("frames", [])
    shown = []
    for n in notes:
        m = TS.search(str(n.get("time", "0:00")))
        t = to_sec(m) if m else 0.0
        near = min(fr, key=lambda f: abs(f["t"] - t)) if fr else None
        shown.append({"t": t, "time": fmt(t), "shown": n.get("shown", ""), "text": n.get("text", ""),
                      "file": near["file"] if near and abs(near["t"] - t) <= 2 else None})

    chapters = analysis.get("chapters", [])
    for i, c in enumerate(chapters):  # fill numeric start/end
        m = TS.search(str(c.get("start", "0:00")))
        c["start_s"] = to_sec(m) if m else 0.0
    for i, c in enumerate(chapters):
        c["end_s"] = chapters[i + 1]["start_s"] if i + 1 < len(chapters) else dur

    record = {"schema": "vidsense.record/1", "meta": meta, "analysis": analysis,
              "transcript": trans["segments"], "shown": shown}
    (out / "record.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")

    events = [(s["start"], 1, f"[{fmt(s['start'])}] SAID: {s['text']}") for s in trans["segments"]]
    for f in shown:
        line = f"[{f['time']}] SHOWN: {f['shown']}" + (f" | ON SCREEN: {f['text']}" if f["text"] else "")
        events.append((f["t"], 0, line))
    for c in chapters:
        events.append((c["start_s"], -1, f"\n## [{fmt(c['start_s'])}] CHAPTER: {c.get('title', '')}"))
    events.sort(key=lambda e: (e[0], e[1]))
    head = f"VIDEO: {meta.get('title', '')} | SOURCE: {meta.get('source', '')} | DURATION: {fmt(dur)}\n"
    if not trans["segments"]:
        head += "NOTE: no transcript (pictures only).\n"
    text = head + "\n".join(e[2] for e in events)
    (out / "timeline.txt").write_text(text, encoding="utf-8")
    print(json.dumps({"ok": True, "record": str(out / "record.json"), "timeline": str(out / "timeline.txt"),
                      "chars": len(text), "chapters": len(chapters), "said": len(trans["segments"]),
                      "shown": len(shown)}, ensure_ascii=False))


def cmd_timeline(a) -> None:  # kept for version 1 instructions
    cmd_record(a)


# ---------------------------------------------------------------- RAG chunks
def _record(dir_: str) -> dict:
    p = Path(dir_) / "record.json"
    if not p.exists():
        die("record.json not found: run `record` first.")
    return json.loads(p.read_text(encoding="utf-8"))


def _chapter_of(rec: dict, t: float) -> str:
    cur = ""
    for c in rec.get("analysis", {}).get("chapters", []):
        if t >= c.get("start_s", 0):
            cur = c.get("title", "")
    return cur


def cmd_chunks(a) -> None:
    rec = _record(a.dir)
    meta = rec["meta"]
    items = [(s["start"], s.get("end", s["start"]), "SAID: " + s["text"]) for s in rec["transcript"]]
    items += [(f["t"], f["t"], "SHOWN: " + f["shown"] + (f" (on screen: {f['text']})" if f["text"] else ""))
              for f in rec["shown"]]
    items.sort()
    bounds = sorted({c.get("start_s", 0) for c in rec.get("analysis", {}).get("chapters", [])})
    chunks, cur, start = [], [], None
    for t0, t1, txt in items:
        crosses = any(start is not None and start < b <= t0 for b in bounds)
        if cur and (t0 - start >= a.seconds or crosses):
            chunks.append((start, last_end, cur))
            cur, start = [], None
        if start is None:
            start = t0
        cur.append(txt)
        last_end = max(t1, t0)
    if cur:
        chunks.append((start, last_end, cur))
    path = Path(a.dir) / "rag_chunks.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for i, (s0, s1, lines) in enumerate(chunks):
            fh.write(json.dumps({"id": f"{slugify(meta.get('title', 'video'))}-{i:04d}", "video": meta.get("title"),
                                 "source": meta.get("source"), "license": meta.get("license", "unknown"),
                                 "start": round(s0, 2), "end": round(s1, 2), "time": f"{fmt(s0)}-{fmt(s1)}",
                                 "chapter": _chapter_of(rec, s0), "text": "\n".join(lines)}, ensure_ascii=False) + "\n")
    print(json.dumps({"ok": True, "chunks": len(chunks), "file": str(path)}))


# ---------------------------------------------------------------- dataset check
def _norm(q: str) -> str:
    return re.sub(r"\W+", " ", q.lower()).strip()


def _evidence_start(row: dict) -> float | None:
    ev = row.get("evidence") or {}
    if isinstance(ev, list):
        ev = ev[0] if ev else {}
    v = ev.get("start", row.get("time")) if isinstance(ev, dict) else None
    if isinstance(v, (int, float)):
        return float(v)
    m = TS.search(str(v or ""))
    return to_sec(m) if m else None


def cmd_check_dataset(a) -> None:
    rec = _record(a.record)
    dur = rec["meta"].get("duration") or 0
    path = Path(a.file)
    rows, errors, seen, dups = [], [], {}, 0
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        before = len(errors)
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            errors.append(f"line {n}: not valid JSON ({e.msg})")
            continue
        if "messages" in row:
            msgs = row["messages"]
            ok = isinstance(msgs, list) and msgs and all(isinstance(m, dict) and m.get("role") in ("system", "user", "assistant")
                                                         and isinstance(m.get("content"), str) for m in msgs)
            if not ok or msgs[-1].get("role") != "assistant":
                errors.append(f"line {n}: messages must be a list of {{role, content}} ending with an assistant turn")
            q = next((m["content"] for m in msgs if m.get("role") == "user"), "")
        elif "question" in row:
            q = row.get("question", "")
            if not str(row.get("answer", "")).strip():
                errors.append(f"line {n}: empty answer")
        elif "instruction" in row:
            q = row.get("instruction", "")
            if not str(row.get("output", "")).strip():
                errors.append(f"line {n}: empty output")
        else:
            errors.append(f"line {n}: unknown format (expected question/answer, instruction/output or messages)")
            continue
        for key in ("source", "license"):
            if not row.get(key):
                errors.append(f"line {n}: missing '{key}'")
        t = _evidence_start(row)
        if t is None:
            errors.append(f"line {n}: missing evidence time (evidence.start or time)")
        elif dur and t > dur + 1:
            errors.append(f"line {n}: evidence time {fmt(t)} is after the end of the video ({fmt(dur)})")
        k = _norm(q)
        if k in seen:
            dups += 1
            errors.append(f"line {n}: duplicate of line {seen[k]}")
        else:
            seen[k] = n
        rows.append((row, t, len(errors) == before))
    report = {"ok": not errors, "rows": len(rows), "duplicates": dups, "errors": errors[:30],
              "more_errors": max(0, len(errors) - 30)}
    good = [(r, t) for r, t, ok in rows if ok]
    if a.split and good:
        # the LAST chapters (in video order) go to test, so no test answer comes from a passage seen in training
        order = [c.get("title", "") for c in sorted(rec.get("analysis", {}).get("chapters", []),
                                                    key=lambda c: c.get("start_s", 0))]
        used = {_chapter_of(rec, t or 0) for _, t in good}
        chapters = [c for c in order if c in used] or sorted(used)
        k = max(1, round(len(chapters) * a.split)) if len(chapters) > 1 else 0
        test_ch = set(chapters[len(chapters) - k:]) if k else set()
        if not test_ch:  # one chapter only: split by time instead
            cut = sorted(t or 0 for _, t in good)[min(len(good) - 1, int(len(good) * (1 - a.split)))]
            is_test = lambda t: (t or 0) >= cut  # noqa: E731
        else:
            is_test = lambda t: _chapter_of(rec, t or 0) in test_ch  # noqa: E731
        train = [r for r, t in good if not is_test(t)]
        test = [r for r, t in good if is_test(t)]
        stem = path.with_suffix("")
        for name, part in (("train", train), ("test", test)):
            Path(f"{stem}_{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part),
                                                     encoding="utf-8")
        report["split"] = {"train": len(train), "test": len(test), "left_out_with_errors": len(rows) - len(good),
                           "test_chapters": [c for c in chapters if c in test_ch],
                           "files": [f"{stem}_train.jsonl", f"{stem}_test.jsonl"]}
    print(json.dumps(report, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- cleanup
def cmd_cleanup(a) -> None:
    out = Path(a.dir)
    meta = _load(out / "meta.json", {})
    if meta.get("keep_video") and not a.force:
        print(json.dumps({"ok": True, "deleted": [], "note": "keep_video is set for this video; nothing deleted."}))
        return
    gone = []
    for f in list(out.glob("video.*")) + list(out.glob("audio.wav")):
        f.unlink(missing_ok=True)
        gone.append(f.name)
    print(json.dumps({"ok": True, "deleted": gone}))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    f = sub.add_parser("fetch"); f.add_argument("url"); f.add_argument("--out", default="vidsense_work"); f.set_defaults(fn=cmd_fetch)
    fr = sub.add_parser("frames"); fr.add_argument("video"); fr.add_argument("--out", default="vidsense_work")
    fr.add_argument("--interval", type=float, default=1.0, help="check the picture every N seconds")
    fr.add_argument("--threshold", type=float, default=0.03, help="0-1, lower keeps smaller changes")
    fr.add_argument("--max-gap", type=float, default=20.0, help="keep at least one frame every N seconds")
    fr.add_argument("--max-frames", type=int, default=120)
    fr.add_argument("--width", type=int, default=768)
    fr.add_argument("--sheet", type=int, default=6, help="frames per contact sheet (1 = no sheets)")
    fr.set_defaults(fn=cmd_frames)
    sub.add_parser("install-whisper").set_defaults(fn=cmd_install_whisper)
    t = sub.add_parser("transcribe"); t.add_argument("video"); t.add_argument("--out", default="vidsense_work")
    t.add_argument("--model", default="small"); t.add_argument("--language", default="auto"); t.set_defaults(fn=cmd_transcribe)
    s = sub.add_parser("subs"); s.add_argument("file"); s.add_argument("--out", default="vidsense_work"); s.set_defaults(fn=cmd_subs)
    tl = sub.add_parser("timeline"); tl.add_argument("dir", nargs="?", default="vidsense_work"); tl.set_defaults(fn=cmd_timeline)
    i = sub.add_parser("init"); i.add_argument("title"); i.add_argument("--source", default="")
    i.add_argument("--kind", default="file", choices=["file", "youtube", "other"])
    i.add_argument("--license", default="unknown", help="e.g. own, company, CC-BY, youtube-standard, unknown")
    i.add_argument("--keep-video", action="store_true"); i.add_argument("--library"); i.add_argument("--reuse", action="store_true")
    i.set_defaults(fn=cmd_init)
    ls = sub.add_parser("list"); ls.add_argument("--library"); ls.set_defaults(fn=cmd_list)
    r = sub.add_parser("record"); r.add_argument("dir", nargs="?", default="."); r.set_defaults(fn=cmd_record)
    c = sub.add_parser("chunks"); c.add_argument("dir", nargs="?", default="."); c.add_argument("--seconds", type=float, default=60)
    c.set_defaults(fn=cmd_chunks)
    d = sub.add_parser("check-dataset"); d.add_argument("file"); d.add_argument("--record", default=".")
    d.add_argument("--split", type=float, default=0.0, help="share of chapters for the test set, e.g. 0.2")
    d.set_defaults(fn=cmd_check_dataset)
    cl = sub.add_parser("cleanup"); cl.add_argument("dir", nargs="?", default="."); cl.add_argument("--force", action="store_true")
    cl.set_defaults(fn=cmd_cleanup)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
