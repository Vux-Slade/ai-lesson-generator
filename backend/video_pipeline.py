from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

from .validator import Lesson

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
VIDEOS_DIR = _PROJECT_ROOT / "lessons" / "videos"


def _ensure_video_dir() -> None:
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)


def _slugify(value: str) -> str:
    slug = value.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    return slug.strip("_")[:40] or "lesson"


def _estimate_scene_durations(lesson: Lesson, minimum_duration: float) -> list[float]:
    words_per_second = 150 / 60
    return [
        max(minimum_duration, len(section.narration.split()) / words_per_second)
        for section in lesson.sections
    ]


def render_lesson_video(
    lesson: Lesson,
    output_dir: Optional[Path | str] = None,
    title_duration: float = 3.0,
    section_duration: float = 5.0,
) -> dict:
    """Render a lightweight, silent slide MP4 preview from a validated lesson.

    Scene timing is estimated from narration length at 150 words per minute, with
    ``section_duration`` acting as the minimum display time for each scene.
    """
    if not isinstance(lesson, Lesson):
        raise ValueError("A validated Lesson object is required.")

    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        raise RuntimeError("ffmpeg is not installed or is not on PATH.")

    target_dir = Path(output_dir) if output_dir is not None else VIDEOS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{_slugify(lesson.topic)}_{int(time.time())}.mp4"
    output_path = target_dir / filename

    scene_durations = _estimate_scene_durations(lesson, section_duration)
    scene_starts = []
    elapsed = title_duration
    for duration in scene_durations:
        scene_starts.append(elapsed)
        elapsed += duration
    total_duration = title_duration + sum(scene_durations)

    with tempfile.TemporaryDirectory(dir=target_dir) as work_dir:
        work_path = Path(work_dir)
        font_candidates = (
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        )
        font_path = next((candidate for candidate in font_candidates if candidate.is_file()), None)
        if font_path is None:
            raise RuntimeError("A supported system font is required for FFmpeg text rendering.")
        shutil.copy2(font_path, work_path / "font.ttf")
        (work_path / "title.txt").write_text(lesson.title, encoding="utf-8")
        (work_path / "topic.txt").write_text(f"Topic: {lesson.topic}", encoding="utf-8")
        filter_parts = [
            f"drawtext=fontfile=font.ttf:expansion=none:fontcolor=white:fontsize=52:textfile=title.txt:x=90:y=120:enable='between(t,0,{title_duration})'",
            f"drawtext=fontfile=font.ttf:expansion=none:fontcolor=#b8d1ff:fontsize=28:textfile=topic.txt:x=90:y=190:enable='between(t,0,{title_duration})'",
        ]

        for index, section in enumerate(lesson.sections):
            start = scene_starts[index]
            end = start + scene_durations[index]
            heading_file = f"heading_{index}.txt"
            content_file = f"content_{index}.txt"
            (work_path / heading_file).write_text(section.heading, encoding="utf-8")
            (work_path / content_file).write_text(section.slide_content, encoding="utf-8")
            filter_parts.append(
                f"drawtext=fontfile=font.ttf:expansion=none:fontcolor=white:fontsize=42:textfile={heading_file}:x=90:y=150:enable='between(t,{start},{end})'"
            )
            filter_parts.append(
                f"drawtext=fontfile=font.ttf:expansion=none:fontcolor=#dfe8ff:fontsize=26:textfile={content_file}:x=90:y=230:line_spacing=12:enable='between(t,{start},{end})'"
            )

        command = [
            ffmpeg_path,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=#0b1020:s=1280x720:d=%0.2f" % total_duration,
            "-vf",
            ",".join(filter_parts),
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            str(output_path),
        ]

        subprocess.run(command, cwd=work_dir, check=True, capture_output=True, text=True)

    return {
        "filename": filename,
        "path": str(output_path),
        "url": f"/api/video/{filename}",
        "title": lesson.title,
        "topic": lesson.topic,
        "duration_seconds": round(total_duration, 2),
        "scene_durations_seconds": [round(duration, 2) for duration in scene_durations],
    }
