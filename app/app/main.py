"""VidSense by AlgerixLabs — web server.

Run:  uvicorn app.main:app --port 8000   then open http://127.0.0.1:8000
"""
from __future__ import annotations

import re
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import engines, media, prompts
from .config import ROOT, settings
from .jobs import STEPS, Job, store

app = FastAPI(title="VidSense by AlgerixLabs", version="0.1.0")
STATIC = ROOT / "static"
VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg", ".3gp"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


# helpers --------------------------------------------------------------------------
def pick_engine(requested: str, kind: str) -> str:
    avail = engines.available()
    if requested != "auto":
        info = avail.get(requested)
        if not info:
            raise HTTPException(400, f"Unknown engine “{requested}”.")
        if not info["ready"]:
            raise HTTPException(400, f"The {requested} engine is not set up on this server (missing API key).")
        if not info[kind]:
            raise HTTPException(400, f"The {requested} engine cannot read YouTube links here. Upload the video file or choose Gemini.")
        return requested
    for name in ("gemini", "claude", "mock"):
        if avail[name]["ready"] and avail[name][kind]:
            return name
    raise HTTPException(400, "No engine is ready. Add GEMINI_API_KEY or ANTHROPIC_API_KEY to the .env file.")


def check_options(field: str, language: str) -> None:
    if field not in prompts.FIELDS:
        raise HTTPException(400, "Unknown field.")
    if language not in prompts.LANGUAGES:
        raise HTTPException(400, "Unknown output language.")


def run_job(job: Job) -> None:
    def work(j: Job, update):
        return engines.get(j.engine).analyze(j, update)

    store.submit(job, work)


def get_job(job_id: str) -> Job:
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "This analysis does not exist (it may have been deleted).")
    return job


# API ------------------------------------------------------------------------------
@app.get("/api/config")
def config():
    return {
        "engines": engines.available(),
        "fields": {k: v["section_title"] for k, v in prompts.FIELDS.items()},
        "languages": list(prompts.LANGUAGES),
        "steps": STEPS,
        "max_upload_mb": settings.max_upload_mb,
    }


class YoutubeRequest(BaseModel):
    url: str = Field(max_length=500)
    field: str = "general"
    language: str = "auto"
    engine: str = "auto"


@app.post("/api/analyze/youtube")
def analyze_youtube(req: YoutubeRequest):
    vid = media.youtube_id(req.url)
    if not vid:
        raise HTTPException(400, "This is not a YouTube video link. Paste a link like https://www.youtube.com/watch?v=…")
    check_options(req.field, req.language)
    engine = pick_engine(req.engine, "youtube")
    job = store.create(
        engine=engine, field=req.field, language=req.language, source_kind="youtube",
        source=media.canonical_youtube_url(vid), youtube_id=vid,
    )
    run_job(job)
    return job.public()


@app.post("/api/analyze/file")
async def analyze_file(
    file: UploadFile = File(...),
    field: str = Form("general"),
    language: str = Form("auto"),
    engine: str = Form("auto"),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(400, f"Unsupported file type “{ext or '?'}”. Use MP4, MOV, MKV, WEBM or AVI.")
    check_options(field, language)
    chosen = pick_engine(engine, "file")
    job = store.create(engine=chosen, field=field, language=language, source_kind="file",
                       source=(file.filename or "video")[:200])
    dest = job.folder / f"video{ext}"
    limit, size = settings.max_upload_mb * 1024 * 1024, 0
    with dest.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                store.delete(job.id)
                raise HTTPException(413, f"The file is larger than {settings.max_upload_mb} MB.")
            out.write(chunk)
    job.video_file = dest.name
    store.save(job)
    run_job(job)
    return job.public()


@app.get("/api/jobs")
def list_jobs():
    out = []
    for j in store.all()[:50]:
        r = store.result(j) if j.status == "done" else None
        out.append({**j.public(), "title": (r or {}).get("title"), "chat": None})
    return out


@app.get("/api/jobs/{job_id}")
def job_detail(job_id: str):
    job = get_job(job_id)
    data = job.public()
    if job.status == "done":
        data["result"] = store.result(job)
    return data


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    get_job(job_id)
    store.delete(job_id)
    return {"deleted": job_id}


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: str):
    job = get_job(job_id)
    if job.status != "error":
        raise HTTPException(409, "Only a failed analysis can be tried again.")
    if job.source_kind == "file" and not (job.video_file and (job.folder / job.video_file).exists()):
        raise HTTPException(409, "The uploaded file is no longer here. Upload it again.")
    job.status, job.progress, job.error, job.notice, job.frames = "queued", 0.0, None, "", []
    store.save(job)
    run_job(job)
    return job.public()


@app.get("/api/jobs/{job_id}/frames/{name}")
def frame(job_id: str, name: str):
    job = get_job(job_id)
    if not SAFE_NAME.match(name) or name not in {f["file"] for f in job.frames}:
        raise HTTPException(404, "Frame not found.")
    return FileResponse(job.folder / "frames" / name, media_type="image/jpeg")


@app.get("/api/jobs/{job_id}/video")
def video(job_id: str):
    job = get_job(job_id)
    if not job.video_file or not (job.folder / job.video_file).exists():
        raise HTTPException(404, "No stored video for this analysis.")
    return FileResponse(job.folder / job.video_file)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


@app.post("/api/jobs/{job_id}/chat")
def chat(job_id: str, req: ChatRequest):
    job = get_job(job_id)
    result = store.result(job)
    if not result:
        raise HTTPException(409, "The analysis is not finished yet.")
    try:
        answer = engines.get(job.engine).chat(job, result, req.question.strip())
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    job.chat += [{"role": "user", "content": req.question.strip()}, {"role": "assistant", "content": answer}]
    store.save(job)
    return {"answer": answer, "chat": job.chat}


@app.get("/api/jobs/{job_id}/export.md", response_class=PlainTextResponse)
def export_markdown(job_id: str):
    job = get_job(job_id)
    r = store.result(job)
    if not r:
        raise HTTPException(409, "The analysis is not finished yet.")
    lines = [f"# {r['title']}", "", f"Source: {job.source}", "", "## Summary", r["summary"], ""]
    if r["key_points"]:
        lines += ["## Key points", *[f"- {p}" for p in r["key_points"]], ""]
    lines += ["## Chapters", *[f"- [{c.get('start')}] **{c.get('title')}** — {c.get('summary')}" for c in r["chapters"]], ""]
    lines += [r["notes_markdown"], ""]
    fs = r["field_section"]
    lines += [f"## {fs.get('title', '')}", *[f"- **{i.get('label')}**: {i.get('content')}" for i in fs.get("items", [])], ""]
    if r["visual_moments"]:
        lines += ["## What is shown on screen"]
        for v in r["visual_moments"]:
            extra = f" — “{v.get('on_screen_text')}”" if v.get("on_screen_text") else ""
            lines.append(f"- [{v.get('time')}] {v.get('description')}{extra}")
        lines.append("")
    lines += ["## Flashcards", *[f"- **Q:** {c.get('front')}  \n  **A:** {c.get('back')}" for c in r["flashcards"]], ""]
    lines += ["## Quiz"]
    for i, q in enumerate(r["quiz"], 1):
        lines.append(f"{i}. {q['question']}")
        lines += [f"   {'ABCDEFGH'[k]}. {o}" for k, o in enumerate(q["options"])]
        lines.append(f"   Answer: {'ABCDEFGH'[q['answer_index']]} ({q.get('time', '')}) — {q.get('explanation', '')}")
    if r["limitations"]:
        lines += ["", "## Limitations", *[f"- {x}" for x in r["limitations"]]]
    name = re.sub(r"[^A-Za-z0-9]+", "-", r["title"]).strip("-")[:60] or "video"
    return PlainTextResponse("\n".join(lines), headers={"Content-Disposition": f'attachment; filename="{name}.md"'})


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
