"""
test_validator.py — Tests for the lesson validation module.

WHY these tests:
- They test validation logic WITHOUT any live AI call (uses mock data).
- The marker will run these with `pytest` to check code quality (R11 + rubric).
- They cover: happy path, missing fields, not enough sections, invalid JSON, code fences.

Run with: pytest backend/tests/test_validator.py -v
"""

import json
import pytest

from backend.validator import (
    Lesson,
    Section,
    Source,
    _strip_code_fence,
    validate_lesson,
)


# ─── Fixture: a valid lesson dict ─────────────────────────────────────────────

def make_valid_lesson_dict(num_sections: int = 4) -> dict:
    """Return a valid lesson dictionary with `num_sections` sections."""
    sections = [
        {
            "heading": f"Section {i + 1}",
            "narration": f"This is the narration for section {i + 1}. It is written for the ear.",
            "slide_content": f"Bullet point {i + 1}",
        }
        for i in range(num_sections)
    ]
    return {
        "title": "Introduction to Photosynthesis",
        "topic": "photosynthesis",
        "sections": sections,
        "sources": [
            {"title": "Wikipedia", "url": "https://en.wikipedia.org/wiki/Photosynthesis"},
            {"title": "Khan Academy", "url": "https://www.khanacademy.org/science"},
        ],
    }


# ─── Tests: _strip_code_fence ─────────────────────────────────────────────────

class TestStripCodeFence:
    """Test that code fences are correctly stripped from AI output."""

    def test_strips_json_fence(self):
        wrapped = "```json\n{\"key\": \"value\"}\n```"
        assert _strip_code_fence(wrapped) == '{"key": "value"}'

    def test_strips_plain_fence(self):
        wrapped = "```\n{\"key\": \"value\"}\n```"
        assert _strip_code_fence(wrapped) == '{"key": "value"}'

    def test_no_fence_unchanged(self):
        raw = '{"key": "value"}'
        assert _strip_code_fence(raw) == '{"key": "value"}'

    def test_whitespace_trimmed(self):
        raw = "   {\"key\": \"value\"}   "
        assert _strip_code_fence(raw) == '{"key": "value"}'


# ─── Tests: validate_lesson ────────────────────────────────────────────────────

class TestValidateLesson:
    """End-to-end tests for validate_lesson()."""

    def test_valid_lesson_passes(self):
        data = make_valid_lesson_dict(4)
        raw = json.dumps(data)
        lesson = validate_lesson(raw)
        assert isinstance(lesson, Lesson)
        assert len(lesson.sections) == 4

    def test_valid_lesson_with_code_fence(self):
        data = make_valid_lesson_dict(4)
        raw = f"```json\n{json.dumps(data)}\n```"
        lesson = validate_lesson(raw)
        assert lesson.title == "Introduction to Photosynthesis"

    def test_more_than_four_sections_allowed(self):
        data = make_valid_lesson_dict(6)
        lesson = validate_lesson(json.dumps(data))
        assert len(lesson.sections) == 6

    def test_invalid_json_raises_value_error(self):
        with pytest.raises(ValueError, match="invalid JSON"):
            validate_lesson("this is not json at all")

    def test_fewer_than_four_sections_raises(self):
        data = make_valid_lesson_dict(3)
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_zero_sections_raises(self):
        data = make_valid_lesson_dict(0)
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_missing_title_raises(self):
        data = make_valid_lesson_dict(4)
        del data["title"]
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_missing_sections_raises(self):
        data = make_valid_lesson_dict(4)
        del data["sections"]
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_empty_narration_raises(self):
        data = make_valid_lesson_dict(4)
        data["sections"][0]["narration"] = "   "
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_empty_heading_raises(self):
        data = make_valid_lesson_dict(4)
        data["sections"][1]["heading"] = ""
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_no_sources_raises(self):
        data = make_valid_lesson_dict(4)
        data["sources"] = []
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_source_missing_url_raises(self):
        data = make_valid_lesson_dict(4)
        data["sources"][0] = {"title": "No URL source"}
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_empty_source_title_raises(self):
        data = make_valid_lesson_dict(4)
        data["sources"][0]["title"] = ""
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))

    def test_lesson_with_quiz_passes(self):
        data = make_valid_lesson_dict(4)
        data["quiz"] = [
            {
                "question": "What pigment absorbs sunlight?",
                "options": ["Chlorophyll", "Hemoglobin", "Carotene", "Melanin"],
                "correct_index": 0,
                "explanation": "Chlorophyll is the green pigment that absorbs light energy."
            }
        ]
        lesson = validate_lesson(json.dumps(data))
        assert len(lesson.quiz) == 1
        assert lesson.quiz[0].question == "What pigment absorbs sunlight?"
        assert lesson.quiz[0].correct_index == 0

    def test_quiz_question_invalid_options_raises(self):
        data = make_valid_lesson_dict(4)
        data["quiz"] = [
            {
                "question": "What pigment absorbs sunlight?",
                "options": ["Only one option"],
                "correct_index": 0,
                "explanation": "Invalid because at least 2 options required."
            }
        ]
        with pytest.raises(ValueError):
            validate_lesson(json.dumps(data))
