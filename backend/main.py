"""
main.py — FastAPI server: the backend for the AI Lesson Generator.

WHY FastAPI:
- Automatic JSON serialisation/deserialisation
- Automatic API docs at /docs (great for viva demonstrations)
- Type hints everywhere = readable, self-documenting code
- Very fast to set up

Architecture:
  Browser (HTML/JS)  ←→  FastAPI (this file)  ←→  Groq API
                                               ←→  Mistral and Cerebras APIs
                                               ←→  Wikipedia API
                                               ←→  lessons/ (JSON files)

The server handles:
  POST /api/generate   — generate a new lesson (R1-R4, R9-R11)
  POST /api/save       — save a lesson to disk (R8)
  GET  /api/load/{filename} — load a saved lesson (R8)
  GET  /api/lessons    — list all saved lessons
  DELETE /api/lessons/{filename} — delete a saved lesson
  GET  /               — serve the frontend HTML
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError, field_validator

from .config import refresh_project_environment
from .lesson_gen import generate_lesson
from .orchestration import workflow_manager
from .slides_export import build_slide_deck
from .storage import delete_lesson, list_saved_lessons, load_lesson, save_lesson
from .validator import Lesson
from .video_pipeline import VIDEOS_DIR, render_lesson_video

app = FastAPI(
    title="AI Lesson Generator",
    description="Generates narrated lessons with slides and an animated avatar.",
    version="1.0.0",
)

# Allow the browser frontend to call the API when running on different ports
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Fine for a local dev project
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve the frontend static files
_FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
if _FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")


# ─── Request / Response models ────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    topic: str
    user_script: Optional[str] = None  # R1: user can paste a script
    persona: Optional[str] = "ted_talk"  # Teaching delivery style
    educational_level: str = "Undergraduate"
    learning_objectives: list[str] = Field(default_factory=list)

    @field_validator("educational_level")
    @classmethod
    def clean_educational_level(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or len(cleaned) > 120:
            raise ValueError("Educational level must be between 1 and 120 characters.")
        return cleaned

    @field_validator("learning_objectives")
    @classmethod
    def clean_learning_objectives(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if len(cleaned) > 8:
            raise ValueError("Provide no more than 8 learning objectives.")
        if any(len(value) > 300 for value in cleaned):
            raise ValueError("Each learning objective must be 300 characters or fewer.")
        return cleaned


class SaveRequest(BaseModel):
    lesson: dict   # The full lesson object from the frontend
    topic: str


class VideoRequest(BaseModel):
    lesson: dict


# ─── Routes ───────────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
async def serve_frontend():
    """Serve the main HTML page."""
    index_path = _FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return JSONResponse({"message": "Frontend not found. Run from project root."}, status_code=404)


@app.post("/api/generate")
async def generate(req: GenerateRequest):
    """
    Generate a new AI lesson on the given topic.

    R1: Accepts topic + optional script.
    R2: Returns ≥4 sections with heading, narration, slide_content.
    Generation automatically researches the topic and selects the configured writer.
    R4: Returns sources with URLs.
    R9: API key is server-side only.
    R10: All errors return clear JSON error messages.
    R11: Output is validated before being returned.
    """
    topic = req.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic must not be empty.")
    if len(topic) > 500:
        raise HTTPException(status_code=400, detail="Topic is too long (max 500 chars).")

    try:
        lesson = generate_lesson(
            topic,
            req.user_script,
            req.persona,
        )
        return lesson.model_dump()
    except EnvironmentError as e:
        # Missing or invalid API key (R10)
        raise HTTPException(status_code=500, detail=f"API key error: {e}")
    except ConnectionError as e:
        # No internet or timeout (R10)
        raise HTTPException(status_code=503, detail=f"Network error: {e}")
    except RuntimeError as e:
        # Preserve provider status semantics instead of mislabeling every failure as a rate limit.
        status_code = 429 if "rate limit" in str(e).lower() else 502
        raise HTTPException(status_code=status_code, detail=str(e))
    except ValueError as e:
        # Malformed AI reply, validation failed (R10)
        raise HTTPException(status_code=422, detail=f"AI response error: {e}")


@app.post("/api/workflows", status_code=202)
async def start_generation_workflow(
    req: GenerateRequest,
    background_tasks: BackgroundTasks,
):
    """Start the orchestrated educational package workflow and return its ID."""
    topic = req.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic must not be empty.")
    if len(topic) > 500:
        raise HTTPException(status_code=400, detail="Topic is too long (max 500 chars).")

    workflow_id = workflow_manager.create()
    background_tasks.add_task(
        workflow_manager.run,
        workflow_id,
        topic=topic,
        educational_level=req.educational_level,
        learning_objectives=req.learning_objectives,
        user_script=req.user_script,
        persona=req.persona,
    )
    return {
        "workflow_id": workflow_id,
        "status": "queued",
        "status_url": f"/api/workflows/{workflow_id}",
    }


@app.get("/api/workflows/{workflow_id}")
async def get_generation_workflow(workflow_id: str):
    """Return real stage progress or the completed package for a workflow."""
    status = workflow_manager.get(workflow_id)
    if status is None:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    return status


@app.post("/api/save")
async def save(req: SaveRequest):
    """
    Save a lesson to a JSON file on disk (R8).
    Returns the filename so the frontend can reference it later.
    """
    try:
        lesson = Lesson.model_validate(req.lesson)
        filename = save_lesson(lesson, req.topic)
        return {"filename": filename, "message": "Lesson saved successfully."}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not save lesson: {e}")


@app.get("/api/load/{filename}")
async def load(filename: str):
    """
    Load a previously saved lesson from disk (R8).
    The lesson does NOT need an AI call to load.
    """
    try:
        lesson = load_lesson(filename)
        return lesson.model_dump()
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=f"Saved lesson is corrupted: {e}")


@app.get("/api/lessons")
async def lessons():
    """Return a list of all saved lessons."""
    return list_saved_lessons()


@app.delete("/api/lessons/{filename}")
async def delete(filename: str):
    """Delete a saved lesson from disk."""
    deleted = delete_lesson(filename)
    if not deleted:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    return {"message": "Lesson deleted successfully."}


@app.get("/api/health")
async def health():
    """Report server and provider-key configuration without exposing credentials."""
    refresh_project_environment()
    has_key = bool(os.environ.get("GROQ_API_KEY", "").strip())
    return {
        "status": "ok",
        "api_key_configured": has_key,
        "gemini_api_key_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        "mistral_api_key_configured": bool(os.environ.get("MISTRAL_API_KEY", "").strip()),
        "cerebras_api_key_configured": bool(os.environ.get("CEREBRAS_API_KEY", "").strip()),
        "zenserp_api_key_configured": bool(os.environ.get("ZENSERP_API_KEY", "").strip()),
    }


@app.post("/api/slides/pptx")
async def download_slides(req: VideoRequest):
    """Return a PowerPoint deck with one slide per generated lesson section."""
    try:
        lesson = Lesson.model_validate(req.lesson)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid lesson payload: {exc}") from exc

    try:
        deck = build_slide_deck(lesson)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    filename = re.sub(r"[^a-z0-9]+", "_", lesson.topic.lower()).strip("_")[:40] or "lesson"
    return Response(
        content=deck,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="{filename}_slides.pptx"'},
    )


@app.post("/api/video/render")
async def render_video(req: VideoRequest):
    """Render a lightweight MP4 preview for the supplied lesson.

    This is a practical fallback for the brief's video-generation requirement and does
    not depend on any external GPU services.
    """
    try:
        lesson = Lesson.model_validate(req.lesson)
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid lesson payload: {exc}") from exc

    try:
        result = render_lesson_video(lesson, output_dir=VIDEOS_DIR)
        return result
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.strip() if exc.stderr else "FFmpeg failed without an error message."
        detail = detail[-2000:]
        raise HTTPException(status_code=500, detail=f"Could not render video: {detail}") from exc


@app.get("/api/video/{filename}")
async def get_video(filename: str):
    """Serve a generated lesson video file."""
    safe_name = Path(filename).name
    video_path = VIDEOS_DIR / safe_name
    if not video_path.exists() or not video_path.is_file():
        raise HTTPException(status_code=404, detail="Video not found.")
    return FileResponse(str(video_path), media_type="video/mp4")
