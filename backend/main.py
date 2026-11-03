"""
main.py — FastAPI server: the backend for the AI Lesson Generator.

WHY FastAPI:
- Automatic JSON serialisation/deserialisation
- Automatic API docs at /docs (great for viva demonstrations)
- Type hints everywhere = readable, self-documenting code
- Very fast to set up

Architecture:
  Browser (HTML/JS)  ←→  FastAPI (this file)  ←→  Gemini API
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
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .lesson_gen import generate_lesson
from .storage import delete_lesson, list_saved_lessons, load_lesson, save_lesson
from .validator import Lesson

# Load .env from the project root (parent of this file's backend/ folder)
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=True)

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


class SaveRequest(BaseModel):
    lesson: dict   # The full lesson object from the frontend
    topic: str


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
    R3: Uses Gemini's Google Search grounding for live web info.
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
        lesson = generate_lesson(topic, req.user_script, req.persona)
        return lesson.model_dump()
    except EnvironmentError as e:
        # Missing or invalid API key (R10)
        raise HTTPException(status_code=500, detail=f"API key error: {e}")
    except ConnectionError as e:
        # No internet or timeout (R10)
        raise HTTPException(status_code=503, detail=f"Network error: {e}")
    except RuntimeError as e:
        # Rate limit or unexpected API error (R10)
        raise HTTPException(status_code=429, detail=str(e))
    except ValueError as e:
        # Malformed AI reply, validation failed (R10)
        raise HTTPException(status_code=422, detail=f"AI response error: {e}")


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
    """Simple health check — used by tests to verify the server is up."""
    has_key = bool(os.environ.get("GROQ_API_KEY", "").strip())
    return {
        "status": "ok",
        "api_key_configured": has_key,
    }
