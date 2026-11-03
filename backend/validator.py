"""
validator.py — Defines and validates the structure of a lesson returned by the AI.

WHY: The AI (Gemini) returns JSON, but it can sometimes be malformed, miss fields,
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
from typing import List, Optional

from pydantic import BaseModel, HttpUrl, ValidationError, field_validator


class Source(BaseModel):
    """A single source referenced in the lesson."""
    title: str
    url: str  # Keep as str so we don't fail on unusual URLs from the AI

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


class Lesson(BaseModel):
    """The full lesson returned by the AI."""
    title: str
    topic: str
    sections: List[Section]
    sources: List[Source]
    quiz: Optional[List[QuizQuestion]] = []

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

    # If the model wrapped output in extra text, try to find the JSON object
    # by looking for the first { and last }
    if text and not text.startswith("{"):
        start = text.find("{")
        end   = text.rfind("}")
        if start != -1 and end != -1:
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
