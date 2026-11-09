from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
_loaded_mtime_ns: int | None = None


def refresh_project_environment() -> None:
    """Reload project settings only when its .env file changes."""
    global _loaded_mtime_ns
    try:
        mtime_ns = _ENV_PATH.stat().st_mtime_ns
    except FileNotFoundError:
        return

    if mtime_ns != _loaded_mtime_ns:
        load_dotenv(dotenv_path=_ENV_PATH, override=True)
        _loaded_mtime_ns = mtime_ns


refresh_project_environment()
