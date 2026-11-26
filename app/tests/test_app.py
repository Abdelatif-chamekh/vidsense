"""End-to-end tests. Run from the project folder:  python -m pytest -q
They use the test engine and a fake Claude client, so no API key or internet is needed."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="vidsense-test-")
os.environ["ENABLE_MOCK"] = "true"
os.environ["ANTHROPIC_API_KEY"] = "test-key"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("media") / "lecture.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "color=c=0x2346A0:s=640x360:d=10",
         "-f", "lavfi", "-i", "color=c=0x19A07A:s=640x360:d=10",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=20",
         "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
         "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)],
        check=True,
    )
    return out


def wait(job_id: str, timeout: float = 60) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        data = client.get(f"/api/jobs/{job_id}").json()
        if data["status"] in ("done", "error"):
            return data
        time.sleep(0.3)
    raise AssertionError("job did not finish")


def test_config():
    cfg = client.get("/api/config").json()
    assert cfg["engines"]["mock"]["ready"]
    assert set(cfg["fields"]) == {"general", "student", "medical", "business"}


def test_rejects_non_youtube_link():
    r = client.post("/api/analyze/youtube", json={"url": "https://example.com/v.mp4"})
    assert r.status_code == 400


def test_youtube_mock_flow():
    r = client.post("/api/analyze/youtube", json={"url": "https://youtu.be/9hE5-98ZeCg", "engine": "mock", "field": "student"})
    assert r.status_code == 200, r.text
    data = wait(r.json()["id"])
    assert data["status"] == "done", data
    res = data["result"]
    assert res["chapters"] and res["quiz"] and res["flashcards"]
    assert all(0 <= q["answer_index"] < len(q["options"]) for q in res["quiz"])
    md = client.get(f"/api/jobs/{data['id']}/export.md")
    assert md.status_code == 200 and md.text.startswith("# ")
    chat = client.post(f"/api/jobs/{data['id']}/chat", json={"question": "What is the main idea?"})
    assert chat.status_code == 200 and chat.json()["answer"]


def test_file_upload_mock_flow_extracts_frames(sample_video: Path):
    with sample_video.open("rb") as fh:
        r = client.post("/api/analyze/file", files={"file": ("lecture.mp4", fh, "video/mp4")},
                        data={"engine": "mock", "field": "medical", "language": "fr"})
    assert r.status_code == 200, r.text
    data = wait(r.json()["id"])
    assert data["status"] == "done", data
    assert [round(f["t"]) for f in data["frames"]] == [0, 10]  # checked every second, kept only when the slide changed
    img = client.get(f"/api/jobs/{data['id']}/frames/{data['frames'][0]['file']}")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/jobs/{data['id']}/frames/..%2Fjob.json").status_code == 404
    vid = client.get(f"/api/jobs/{data['id']}/video", headers={"Range": "bytes=0-99"})
    assert vid.status_code == 206


def test_rejects_wrong_file_type():
    r = client.post("/api/analyze/file", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_claude_pipeline_with_fake_model(sample_video: Path, monkeypatch):
    """Runs the real ffmpeg steps and checks that speech + frames reach the final prompt."""
    from app.engines import claude_engine, pipeline

    seen: dict[str, str] = {}

    def fake_transcribe(job, video, duration, update, lo, hi):
        return [{"start": 1.0, "end": 4.0, "text": "Today we study the cardiac cycle."}]

    def fake_ask(self, system, content, max_tokens=4000):
        if isinstance(content, list):  # frame batch
            n = sum(1 for c in content if c["type"] == "image")
            return json.dumps([{"time": "00:00", "shown": f"Slide {i + 1}", "text": "Systole / Diastole"} for i in range(n)])
        seen["timeline"] = content
        return json.dumps({
            "title": "Cardiac cycle", "summary": "s", "key_points": ["k"],
            "chapters": [{"start": "00:00", "title": "Intro", "summary": "x"}],
            "notes_markdown": "## Intro", "visual_moments": [], "field_section": {"title": "Clinical points", "items": []},
            "flashcards": [{"front": "f", "back": "b"}],
            "quiz": [{"question": "q", "options": ["a", "b", "c", "d"], "answer_index": 7, "explanation": "e", "time": "00:01"},
                     {"question": "q2", "options": ["a", "b", "c", "d"], "answer_index": 1, "explanation": "e", "time": "00:02"}],
            "timeline": [], "limitations": [],
        })

    monkeypatch.setattr(pipeline, "transcribe", fake_transcribe)
    monkeypatch.setattr(claude_engine.ClaudeEngine, "_ask", fake_ask)

    with sample_video.open("rb") as fh:
        r = client.post("/api/analyze/file", files={"file": ("lecture.mp4", fh, "video/mp4")},
                        data={"engine": "claude", "field": "medical"})
    data = wait(r.json()["id"])
    assert data["status"] == "done", data.get("error")
    assert "SAID: Today we study the cardiac cycle." in seen["timeline"]
    assert "SHOWN: Slide 1 | ON-SCREEN TEXT: Systole / Diastole" in seen["timeline"]
    assert len(data["result"]["quiz"]) == 1  # the question with an impossible answer was dropped
    assert data["result"]["duration"] == "00:20"


def test_claude_refuses_youtube_without_download_permission():
    r = client.post("/api/analyze/youtube", json={"url": "https://youtu.be/9hE5-98ZeCg", "engine": "claude"})
    assert r.status_code == 400


def test_gemini_uses_best_available_model_and_remembers(monkeypatch):
    """Best model first; a busy one (503) is skipped at once, an unusable one is dropped, and the
    next video starts directly on the model that worked."""
    from app.config import settings
    from app.engines import gemini_engine
    from app.jobs import store

    monkeypatch.setattr(gemini_engine, "ROUND_DELAYS", [0, 0])
    monkeypatch.setattr(settings, "gemini_api_key", "test")
    monkeypatch.setattr(settings, "gemini_models", ["best-model", "missing-model", "backup-model"])
    (settings.data_dir / "model_health.json").unlink(missing_ok=True)

    calls = []

    class FakeModels:
        def generate_content(self, model, contents, config):
            calls.append(model)
            if model == "best-model":
                raise RuntimeError("503 UNAVAILABLE. This model is currently experiencing high demand.")
            if model == "missing-model":
                raise RuntimeError("404 NOT_FOUND. models/missing-model is not found for API version v1beta")
            class R:
                text = json.dumps({"title": "OK", "summary": "s", "key_points": [], "chapters": [],
                                   "notes_markdown": "", "visual_moments": [], "field_section": {"title": "t", "items": []},
                                   "flashcards": [], "quiz": [], "timeline": [], "limitations": []})
            return R()

    def run_once():
        engine = gemini_engine.GeminiEngine()
        engine.client = type("C", (), {"models": FakeModels()})()
        job = store.create(engine="gemini", field="general", language="auto", source_kind="youtube",
                           source="https://www.youtube.com/watch?v=9hE5-98ZeCg", youtube_id="9hE5-98ZeCg")
        return engine.analyze(job, lambda s, p, m: None)

    result = run_once()
    assert result["title"] == "OK" and result["model"] == "backup-model"
    assert calls == ["best-model", "missing-model", "backup-model"]  # no waiting between models

    calls.clear()
    assert run_once()["model"] == "backup-model"
    assert calls == ["backup-model"]  # busy model pushed back, unusable one skipped
    assert gemini_engine.ordered_models() == ["backup-model", "best-model"]


def test_busy_error_message_is_not_about_the_video():
    from app.engines.gemini_engine import _friendly

    msg = _friendly("503 UNAVAILABLE. {'error': {'code': 503, 'message': 'This model is currently experiencing high demand.', 'status': 'UNAVAILABLE'}}")
    assert "overloaded" in msg and "public" not in msg


def test_retry_failed_job():
    from app.jobs import store

    job = store.create(engine="mock", field="general", language="auto", source_kind="youtube",
                       source="https://www.youtube.com/watch?v=9hE5-98ZeCg", youtube_id="9hE5-98ZeCg")
    job.status, job.error = "error", "boom"
    store.save(job)
    r = client.post(f"/api/jobs/{job.id}/retry")
    assert r.status_code == 200, r.text
    assert wait(job.id)["status"] == "done"


def test_gemini_looks_less_often_when_video_too_long(monkeypatch):
    from app.config import settings
    from app.engines import gemini_engine
    from app.jobs import store

    monkeypatch.setattr(settings, "gemini_api_key", "test")
    monkeypatch.setattr(settings, "gemini_models", ["m"])
    (settings.data_dir / "model_health.json").unlink(missing_ok=True)
    seen = []

    class FakeModels:
        def generate_content(self, model, contents, config):
            fps = contents[0].video_metadata.fps
            seen.append(fps)
            if fps > 0.15:
                raise RuntimeError("400 INVALID_ARGUMENT. The input token count (1500000) exceeds the maximum number of tokens allowed (1048576).")
            class R:
                text = json.dumps({"title": "Long", "summary": "", "key_points": [], "chapters": [], "notes_markdown": "",
                                   "visual_moments": [], "field_section": {"title": "t", "items": []},
                                   "flashcards": [], "quiz": [], "timeline": [], "limitations": []})
            return R()

    engine = gemini_engine.GeminiEngine()
    engine.client = type("C", (), {"models": FakeModels()})()
    job = store.create(engine="gemini", field="general", language="auto", source_kind="youtube",
                       source="https://www.youtube.com/watch?v=9hE5-98ZeCg", youtube_id="9hE5-98ZeCg")
    assert engine.analyze(job, lambda s, p, m: None)["title"] == "Long"
    assert seen == [1.0, 0.2, 0.1]  # 1 s, then 5 s, then 10 s
