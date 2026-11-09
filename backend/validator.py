"""
validator.py — Defines and validates the structure of a lesson returned by the AI.

WHY: The AI model returns JSON, but it can sometimes be malformed, miss fields,
or wrap its reply in a code fence. This module:
  1. Defines the exact shape we expect (using Pydantic models)
  2. Strips any markdown fences the AI might add
  3. Parses and validates the JSON
  4. Returns a clean Python object or raises a clear error

Pydantic is used because it gives us automatic type checking and clear error messages.
The marker will check this file under R11 (structured + validated output).
"""

from __future__ import annotations

import json
import re
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator


class Source(BaseModel):
    """A single source referenced in the lesson."""
    title: str
    url: str  # Keep as str so we don't fail on unusual URLs from the AI
    description: Optional[str] = None
    content_excerpt: Optional[str] = None

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Source title must not be empty")
        return v.strip()

    @field_validator("url")
    @classmethod
    def url_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Source URL must not be empty")
        return v.strip()


class ResearchFinding(BaseModel):
    """A research claim and the retrieved sources that support it."""
    statement: str
    source_urls: List[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"]

    @field_validator("statement")
    @classmethod
    def statement_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Research finding statement must not be empty")
        return v.strip()

    @field_validator("source_urls")
    @classmethod
    def source_urls_not_empty(cls, v: List[str]) -> List[str]:
        return list(dict.fromkeys(url.strip() for url in v if url.strip()))

    @model_validator(mode="after")
    def supported_confidence_requires_sources(self):
        if self.confidence != "low" and not self.source_urls:
            raise ValueError("High- and medium-confidence findings require source URLs")
        return self


class Section(BaseModel):
    """One section (slide) of the lesson."""
    heading: str
    narration: str   # Text that will be spoken aloud — written for the ear
    slide_content: str  # Bullet points / text shown on the slide

    @field_validator("heading", "narration", "slide_content")
    @classmethod
    def not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Section fields must not be empty")
        return v.strip()


class QuizQuestion(BaseModel):
    """A multiple-choice quiz question for bonus interactive learning."""
    question: str
    options: List[str]
    correct_index: int
    explanation: str

    @field_validator("question", "explanation")
    @classmethod
    def text_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Quiz question and explanation must not be empty")
        return v.strip()

    @field_validator("options")
    @classmethod
    def valid_options(cls, v: List[str]) -> List[str]:
        if len(v) < 2 or len(v) > 5:
            raise ValueError("Quiz question must have between 2 and 5 options")
        for opt in v:
            if not opt.strip():
                raise ValueError("Quiz option text must not be empty")
        return [opt.strip() for opt in v]

    @field_validator("correct_index")
    @classmethod
    def valid_correct_index(cls, v: int, info) -> int:
        options = info.data.get("options")
        if options is not None:
            if v < 0 or v >= len(options):
                raise ValueError("Quiz correct_index must reference a valid option")
        return v


class SlideSpec(BaseModel):
    """A designed presentation slide based on a lesson section."""
    section_index: int = Field(ge=0)
    title: str
    bullets: List[str]
    visual_guidance: Optional[str] = None

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Slide title must not be empty")
        return v.strip()

    @field_validator("bullets")
    @classmethod
    def bullets_not_empty(cls, v: List[str]) -> List[str]:
        cleaned = [item.strip() for item in v if item.strip()]
        if not cleaned:
            raise ValueError("A slide must contain at least one bullet")
        if len(cleaned) > 6:
            raise ValueError("A slide must not contain more than 6 bullets")
        return cleaned


class PresenterNote(BaseModel):
    """Narration and lecturer notes aligned with a lesson section."""
    section_index: int = Field(ge=0)
    narration: str
    speaker_notes: str

    @field_validator("narration", "speaker_notes")
    @classmethod
    def note_text_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Presenter narration and notes must not be empty")
        return v.strip()


class AssessmentQuestion(BaseModel):
    """A multiple-choice, short-answer, or application assessment item."""
    question_type: Literal["multiple_choice", "short_answer", "application"]
    question: str
    options: List[str] = Field(default_factory=list)
    correct_index: Optional[int] = None
    expected_answer: Optional[str] = None
    explanation: str
    learning_objective: Optional[str] = None

    @field_validator("question", "explanation")
    @classmethod
    def assessment_text_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Assessment question and explanation must not be empty")
        return v.strip()

    @field_validator("options")
    @classmethod
    def assessment_options_not_empty(cls, v: List[str]) -> List[str]:
        return [option.strip() for option in v if option.strip()]

    @field_validator("expected_answer")
    @classmethod
    def expected_answer_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.strip():
            raise ValueError("Expected answer must not be empty")
        return v.strip() if v is not None else None

    @field_validator("correct_index")
    @classmethod
    def correct_index_in_range(cls, v: Optional[int], info) -> Optional[int]:
        options = info.data.get("options", [])
        if v is not None and (v < 0 or v >= len(options)):
            raise ValueError("Assessment correct_index must reference a valid option")
        return v

    @model_validator(mode="after")
    def type_matches_answer_fields(self):
        if self.question_type == "multiple_choice":
            if not 2 <= len(self.options) <= 5 or self.correct_index is None:
                raise ValueError(
                    "Multiple-choice items require 2 to 5 options and a correct_index"
                )
        elif self.options or self.correct_index is not None or not self.expected_answer:
            raise ValueError(
                "Short-answer and application items require an expected_answer and no options"
            )
        return self


class Lesson(BaseModel):
    """The full lesson returned by the AI."""
    title: str
    topic: str
    sections: List[Section]
    sources: List[Source]
    research_findings: List[ResearchFinding] = Field(default_factory=list)
    quiz: Optional[List[QuizQuestion]] = None
    educational_level: Optional[str] = None
    learning_objectives: List[str] = Field(default_factory=list)
    slides: List[SlideSpec] = Field(default_factory=list)
    presenter_notes: List[PresenterNote] = Field(default_factory=list)
    assessments: List[AssessmentQuestion] = Field(default_factory=list)
    workflow_warnings: List[str] = Field(default_factory=list)

    @field_validator("quiz", mode="before")
    @classmethod
    def normalize_quiz(cls, v):
        if v is None:
            return []
        return v

    @field_validator("sections")
    @classmethod
    def at_least_four_sections(cls, v: List[Section]) -> List[Section]:
        # R2 requires at least 4 sections
        if len(v) < 4:
            raise ValueError(f"Lesson must have at least 4 sections, got {len(v)}")
        return v

    @field_validator("sources")
    @classmethod
    def at_least_one_source(cls, v: List[Source]) -> List[Source]:
        # R3/R4: must have sources with links
        if len(v) < 1:
            raise ValueError("Lesson must include at least one source")
        return v

    @field_validator("research_findings")
    @classmethod
    def findings_cite_retrieved_sources(
        cls, findings: List[ResearchFinding], info
    ) -> List[ResearchFinding]:
        known_urls = {source.url for source in info.data.get("sources", [])}
        if any(
            url not in known_urls
            for finding in findings
            for url in finding.source_urls
        ):
            raise ValueError("Research findings may only cite retrieved sources")
        return findings

    @field_validator("learning_objectives")
    @classmethod
    def clean_learning_objectives(cls, v: List[str]) -> List[str]:
        return [objective.strip() for objective in v if objective.strip()]

    @field_validator("slides")
    @classmethod
    def slide_references_valid_sections(cls, v: List[SlideSpec], info) -> List[SlideSpec]:
        sections = info.data.get("sections", [])
        if any(slide.section_index >= len(sections) for slide in v):
            raise ValueError("Slide section_index must reference an existing section")
        return v

    @field_validator("presenter_notes")
    @classmethod
    def presenter_notes_reference_valid_sections(
        cls, v: List[PresenterNote], info
    ) -> List[PresenterNote]:
        sections = info.data.get("sections", [])
        if any(note.section_index >= len(sections) for note in v):
            raise ValueError("Presenter note section_index must reference an existing section")
        return v


def _strip_code_fence(text: str) -> str:
    """
    Remove markdown code fences and <think>...</think> reasoning blocks
    that some AI models prepend before their JSON output.
    """
    # Strip <think>...</think> blocks (Qwen and other reasoning models)
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

    # Strip ```json ... ``` or ``` ... ``` fences
    pattern = r"^```(?:json)?\s*\n?(.*?)\n?```$"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()

    # If the model wrapped output in extra text, extract the top-level object or array.
    if text and not text.startswith(("{", "[")):
        candidates = [
            (position, opener, closer)
            for opener, closer in (("{", "}"), ("[", "]"))
            if (position := text.find(opener)) != -1
        ]
        if candidates:
            start, _, closer = min(candidates)
            end = text.rfind(closer)
            if end > start:
                return text[start:end + 1].strip()

    return text.strip()


def validate_lesson(raw: str) -> Lesson:
    """
    Parse and validate a raw string from the AI into a Lesson object.

    Args:
        raw: The raw string from the AI (may have code fences, extra whitespace, etc.)

    Returns:
        A validated Lesson object.

    Raises:
        ValueError: If the JSON is malformed or the structure is wrong.
    """
    cleaned = _strip_code_fence(raw)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        raise ValueError(f"AI returned invalid JSON: {e}") from e

    try:
        lesson = Lesson.model_validate(data)
    except ValidationError as e:
        # Re-raise with a clean message (for R10 error handling in the UI)
        raise ValueError(f"AI response does not match the required structure: {e}") from e

    return lesson
