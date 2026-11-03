"""
storage.py — Save and load lessons to/from JSON files on disk.

WHY: Requirement R8 says lessons must be saveable and reloadable WITHOUT calling the AI again.
This is important for the demo (if the internet fails you can load a saved lesson),
for cost control (no repeat API calls), and it's a clean separation of concerns.

Design decisions:
- We save to the /lessons directory (relative to project root).
- Filename is generated from the topic slug + timestamp so it's unique and human-readable.
- We validate on load too, so a corrupted file gives a clear error instead of a crash.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from .validator import Lesson, validate_lesson

# Resolve the lessons directory relative to this file's project root
_PROJECT_ROOT = Path(__file__).parent.parent
LESSONS_DIR = _PROJECT_ROOT / "lessons"


def _ensure_lessons_dir() -> None:
    """Create the lessons directory if it doesn't exist."""
    LESSONS_DIR.mkdir(parents=True, exist_ok=True)


def _topic_slug(topic: str) -> str:
    """
    Turn a topic string into a safe filename-friendly slug.
    e.g. "Machine Learning!" → "machine_learning"
    """
    slug = topic.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    slug = slug.strip("_")
    return slug[:50]  # Keep filenames reasonable


def save_lesson(lesson: Lesson, topic: str) -> str:
    """
    Save a Lesson object to a JSON file.

    Args:
        lesson: The validated Lesson object.
        topic:  The original topic string (used for the filename).

    Returns:
        The filename (not the full path) of the saved lesson — returned to
        the frontend so it can offer a "Load" button for this lesson later.
    """
    _ensure_lessons_dir()

    slug = _topic_slug(topic)
    timestamp = int(time.time())
    filename = f"{slug}_{timestamp}.json"
    filepath = LESSONS_DIR / filename

    with open(filepath, "w", encoding="utf-8") as f:
        # model_dump() converts the Pydantic object to a plain dict
        json.dump(lesson.model_dump(), f, ensure_ascii=False, indent=2)

    return filename


def load_lesson(filename: str) -> Lesson:
    """
    Load a lesson from a JSON file and validate it.

    Args:
        filename: The filename (not path) of the saved lesson.

    Returns:
        A validated Lesson object.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file content is invalid.
    """
    _ensure_lessons_dir()

    # Security: strip any path traversal attempts
    safe_filename = Path(filename).name
    filepath = LESSONS_DIR / safe_filename

    if not filepath.exists():
        raise FileNotFoundError(f"Saved lesson '{safe_filename}' not found")

    with open(filepath, "r", encoding="utf-8") as f:
        raw = f.read()

    return validate_lesson(raw)


def delete_lesson(filename: str) -> bool:
    """
    Delete a saved lesson file.

    Args:
        filename: The filename (not path) of the saved lesson.

    Returns:
        True if deleted, False if file was not found.
    """
    _ensure_lessons_dir()
    safe_filename = Path(filename).name
    filepath = LESSONS_DIR / safe_filename

    if filepath.exists() and filepath.is_file():
        filepath.unlink()
        return True
    return False


def list_saved_lessons() -> list[dict]:
    """
    Return a list of all saved lessons as dicts with filename and metadata.

    Returns:
        List of dicts: [{"filename": ..., "title": ..., "topic": ...}, ...]
    """
    _ensure_lessons_dir()

    results = []
    for filepath in sorted(LESSONS_DIR.glob("*.json"), reverse=True):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            results.append({
                "filename": filepath.name,
                "title": data.get("title", "Untitled"),
                "topic": data.get("topic", ""),
            })
        except Exception:
            # Skip corrupted files gracefully
            pass

    return results
