"""Background jobs: each analysis runs in a worker thread and is saved to data/jobs/<id>/."""
from __future__ import annotations

import json
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from .config import settings

JOBS_DIR = settings.data_dir / "jobs"
JOBS_DIR.mkdir(parents=True, exist_ok=True)

# The steps shown in the UI, in order.
STEPS = ["queued", "fetching", "listening", "looking", "writing", "done"]


@dataclass
class Job:
    id: str
    engine: str
    field: str
    language: str
    source_kind: str            # "youtube" | "file"
    source: str                 # YouTube URL or original file name
    youtube_id: str | None = None
    video_file: str | None = None   # name of the stored video inside the job folder
    status: str = "queued"
    progress: float = 0.0
    message: str = ""
    notice: str = ""            # human-readable note shown during processing (e.g. "Gemini is busy, retrying")
    error: str | None = None
    created: float = field(default_factory=time.time)
    finished: float | None = None
    frames: list[dict] = field(default_factory=list)   # [{"t": s, "file": name}]
    chat: list[dict] = field(default_factory=list)     # [{"role", "content"}]

    @property
    def folder(self) -> Path:
        return JOBS_DIR / self.id

    def public(self) -> dict[str, Any]:
        d = asdict(self)
        d["has_result"] = (self.folder / "result.json").exists()
        return d


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=settings.max_parallel_jobs)
        self._load()

    # persistence -------------------------------------------------------
    def _load(self) -> None:
        for meta in JOBS_DIR.glob("*/job.json"):
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
                job = Job(**data)
                if job.status not in ("done", "error"):  # interrupted by a restart
                    job.status, job.error = "error", "The server restarted before this analysis finished."
                self._jobs[job.id] = job
            except Exception:  # noqa: BLE001 - skip unreadable entries
                continue

    def save(self, job: Job) -> None:
        job.folder.mkdir(parents=True, exist_ok=True)
        tmp = job.folder / "job.json.tmp"
        tmp.write_text(json.dumps(asdict(job), ensure_ascii=False), encoding="utf-8")
        tmp.replace(job.folder / "job.json")

    # access --------------------------------------------------------------
    def create(self, **kwargs: Any) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], **kwargs)
        job.folder.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._jobs[job.id] = job
        self.save(job)
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def all(self) -> list[Job]:
        return sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)

    def delete(self, job_id: str) -> bool:
        import shutil  # noqa: PLC0415

        job = self._jobs.pop(job_id, None)
        if not job:
            return False
        shutil.rmtree(job.folder, ignore_errors=True)
        return True

    def result(self, job: Job) -> dict[str, Any] | None:
        p = job.folder / "result.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def save_result(self, job: Job, result: dict[str, Any]) -> None:
        (job.folder / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    # running -------------------------------------------------------------
    def submit(self, job: Job, work: Callable[[Job, Callable[[str, float, str], None]], dict[str, Any]]) -> None:
        def update(status: str, progress: float, message: str = "") -> None:
            job.status, job.progress, job.message = status, round(min(max(progress, 0), 1), 3), message
            self.save(job)

        def run() -> None:
            job.error, job.notice, job.finished = None, "", None
            try:
                update("fetching", 0.02, "")
                result = work(job, update)
                self.save_result(job, result)
                job.finished = time.time()
                update("done", 1.0, "")
            except Exception as exc:  # noqa: BLE001 - shown to the user
                job.error = str(exc) or exc.__class__.__name__
                job.notice = ""
                job.finished = time.time()
                (job.folder / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
                update("error", job.progress, "")

        self._pool.submit(run)


store = JobStore()
