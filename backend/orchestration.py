from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass, field
from uuid import uuid4

from .agents import (
    analyze_research,
    design_lesson,
    design_slides,
)
from .research import collect_web_research, collect_wikipedia_research
from .storage import save_lesson
from .validator import (
    AssessmentQuestion,
    Lesson,
    PresenterNote,
    SlideSpec,
    Source,
)

_STAGES = (
    "research",
    "analysis",
    "lesson",
    "slides",
    "presentation",
    "assessment",
)


@dataclass
class WorkflowRecord:
    workflow_id: str
    status: str = "queued"
    current_stage: str = "queued"
    stages: dict[str, str] = field(
        default_factory=lambda: {stage: "pending" for stage in _STAGES}
    )
    messages: list[dict[str, str]] = field(default_factory=list)
    lesson: dict | None = None
    saved_filename: str | None = None
    error: str | None = None


class WorkflowManager:
    """Runs single-process lesson workflows and exposes their real stage progress."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: dict[str, WorkflowRecord] = {}

    def create(self) -> str:
        workflow_id = uuid4().hex
        with self._lock:
            self._records[workflow_id] = WorkflowRecord(workflow_id=workflow_id)
        return workflow_id

    def run(
        self,
        workflow_id: str,
        *,
        topic: str,
        educational_level: str,
        learning_objectives: list[str],
        user_script: str | None,
        persona: str | None,
    ) -> None:
        self._update(workflow_id, status="running")
        try:
            lesson = generate_learning_package(
                topic=topic,
                educational_level=educational_level,
                learning_objectives=learning_objectives,
                user_script=user_script,
                persona=persona,
                on_stage=self._stage_callback(workflow_id),
                on_lesson_ready=self._lesson_ready_callback(workflow_id),
            )
        except (ConnectionError, EnvironmentError, RuntimeError, TypeError, ValueError) as exc:
            logging.getLogger(__name__).exception("Lesson workflow %s failed", workflow_id)
            self._update(
                workflow_id,
                status="failed",
                stage="failed",
                message=str(exc),
                error=str(exc),
            )
            return
        saved_filename = None
        try:
            saved_filename = save_lesson(lesson, topic)
        except OSError as exc:
            warning = f"Package could not be saved to the local archive: {exc}"
            logging.getLogger(__name__).exception("Could not save workflow package %s", workflow_id)
            lesson = Lesson.model_validate(
                {
                    **lesson.model_dump(),
                    "workflow_warnings": [*lesson.workflow_warnings, warning],
                }
            )
        self._update(
            workflow_id,
            status="completed",
            stage="completed",
            lesson=lesson.model_dump(),
            saved_filename=saved_filename,
            message=(
                f"Educational package is ready and saved as {saved_filename}."
                if saved_filename
                else "Educational package is ready; local archive save failed."
            ),
        )

    def get(self, workflow_id: str) -> dict | None:
        with self._lock:
            record = self._records.get(workflow_id)
            if record is None:
                return None
            return {
                "workflow_id": record.workflow_id,
                "status": record.status,
                "current_stage": record.current_stage,
                "stages": dict(record.stages),
                "messages": list(record.messages),
                "lesson": record.lesson,
                "saved_filename": record.saved_filename,
                "error": record.error,
            }

    def _stage_callback(self, workflow_id: str):
        def update(stage: str, state: str, message: str) -> None:
            self._update(
                workflow_id,
                stage=stage,
                stage_state=state,
                message=message,
            )

        return update

    def _lesson_ready_callback(self, workflow_id: str):
        def publish(lesson: Lesson) -> None:
            self._update(workflow_id, lesson=lesson.model_dump())

        return publish

    def _update(
        self,
        workflow_id: str,
        *,
        status: str | None = None,
        stage: str | None = None,
        stage_state: str | None = None,
        message: str | None = None,
        lesson: dict | None = None,
        saved_filename: str | None = None,
        error: str | None = None,
    ) -> None:
        with self._lock:
            record = self._records.get(workflow_id)
            if record is None:
                return
            if status:
                record.status = status
            if stage:
                if stage == "failed" and record.current_stage in record.stages:
                    record.stages[record.current_stage] = "failed"
                record.current_stage = stage
            if stage and stage_state and stage in record.stages:
                record.stages[stage] = stage_state
            if message:
                record.messages.append({"stage": stage or record.current_stage, "message": message})
            if lesson is not None:
                record.lesson = lesson
            if saved_filename is not None:
                record.saved_filename = saved_filename
            if error is not None:
                record.error = error


workflow_manager = WorkflowManager()


def _unique_sources(sources: list[Source]) -> list[Source]:
    unique: list[Source] = []
    seen: set[str] = set()
    for source in sources:
        if source.url not in seen:
            unique.append(source)
            seen.add(source.url)
    return unique


def _fallback_slides(lesson: Lesson) -> list[SlideSpec]:
    slides = []
    for index, section in enumerate(lesson.sections):
        bullets = [
            item.strip(" \t•-*")
            for item in re.split(r"\r?\n|(?=•\s)", section.slide_content)
            if item.strip(" \t•-*")
        ][:6]
        slides.append(
            SlideSpec(
                section_index=index,
                title=section.heading,
                bullets=bullets or [section.narration[:220]],
                visual_guidance="",
            )
        )
    return slides


def _fallback_presenter_notes(lesson: Lesson) -> list[PresenterNote]:
    return [
        PresenterNote(
            section_index=index,
            narration=section.narration,
            speaker_notes=section.slide_content,
        )
        for index, section in enumerate(lesson.sections)
    ]


def _fallback_assessments(lesson: Lesson) -> list[AssessmentQuestion]:
    return [
        AssessmentQuestion(
            question_type="multiple_choice",
            question=item.question,
            options=item.options,
            correct_index=item.correct_index,
            explanation=item.explanation,
            learning_objective=(
                lesson.learning_objectives[0] if lesson.learning_objectives else None
            ),
        )
        for item in (lesson.quiz or [])
    ]


def generate_learning_package(
    *,
    topic: str,
    educational_level: str = "Undergraduate",
    learning_objectives: list[str] | None = None,
    user_script: str | None = None,
    persona: str | None = "ted_talk",
    on_stage=None,
    on_lesson_ready=None,
) -> Lesson:
    objectives = learning_objectives or []
    warnings: list[str] = []

    def set_stage(stage: str, state: str, message: str) -> None:
        if on_stage:
            on_stage(stage, state, message)

    set_stage("research", "in_progress", "Research agent is collecting sources and page excerpts.")
    web_sources, research_warnings = collect_web_research(topic)
    warnings.extend(research_warnings)
    wiki_sources: list[Source] = []
    try:
        wiki_sources = collect_wikipedia_research(topic)
    except (ConnectionError, ValueError) as exc:
        warnings.append(f"Wikipedia research unavailable: {exc}")
        logging.getLogger(__name__).warning("Wikipedia fallback failed: %s", exc)
    sources = _unique_sources([*web_sources, *wiki_sources])
    if not sources:
        raise ValueError(
            "Research found no usable sources. Configure Zenserp or Groq search and check internet access."
        )
    set_stage(
        "research",
        "completed",
        f"Research collected {len(sources)} sources with available excerpts.",
    )

    set_stage("analysis", "in_progress", "Research analyst is organizing evidence and objectives.")
    analysis = analyze_research(
        topic,
        educational_level,
        objectives,
        user_script,
        sources,
    )
    set_stage(
        "analysis",
        "completed",
        f"Research analysis prepared {len(analysis.key_points)} evidence-backed points.",
    )

    set_stage("lesson", "in_progress", "Lesson designer is writing the lesson.")
    lesson = design_lesson(
        topic,
        educational_level,
        objectives,
        user_script,
        persona,
        analysis,
        sources,
    )
    set_stage("lesson", "completed", "Lesson content is validated.")

    presenter_notes = _fallback_presenter_notes(lesson)
    assessments = _fallback_assessments(lesson)
    set_stage(
        "presentation",
        "completed",
        "Presenter narration is ready from the lesson sections.",
    )
    set_stage(
        "assessment",
        "completed",
        "The lesson quiz is ready and aligned with its content.",
    )
    set_stage("slides", "in_progress", "Designing distributable slides in the background.")

    if on_lesson_ready:
        ready_lesson = Lesson.model_validate(
            {
                **lesson.model_dump(),
                "slides": [slide.model_dump() for slide in _fallback_slides(lesson)],
                "presenter_notes": [
                    note.model_dump() for note in _fallback_presenter_notes(lesson)
                ],
                "assessments": [
                    item.model_dump() for item in _fallback_assessments(lesson)
                ],
                "workflow_warnings": warnings,
            }
        )
        on_lesson_ready(ready_lesson)

    try:
        slides = design_slides(lesson)
    except (ConnectionError, EnvironmentError, RuntimeError, TypeError, ValueError) as exc:
        logging.getLogger(__name__).exception("Slide agent failed")
        set_stage("slides", "failed", f"Slide agent failed: {exc}")
        slides = _fallback_slides(lesson)
        warnings.append(
            f"Slide agent failed ({exc}); generated slides from lesson content."
        )
    else:
        set_stage("slides", "completed", "Designed slides are ready.")

    complete_lesson = Lesson.model_validate(
        {
            **lesson.model_dump(),
            "slides": [slide.model_dump() for slide in slides],
            "presenter_notes": [note.model_dump() for note in presenter_notes],
            "assessments": [item.model_dump() for item in assessments],
            "quiz": [item.model_dump() for item in lesson.quiz or []],
            "workflow_warnings": warnings,
        }
    )
    return complete_lesson
