"""
test_storage.py — Tests for the lesson save/load system.

WHY these tests:
- R8 says lessons must be saveable and loadable without calling the AI.
- These tests verify that save → load round-trips work correctly.
- They also test security (path traversal) and graceful handling of corrupted files.
- No live AI call is made — we use a real temporary directory.

Run with: pytest backend/tests/test_storage.py -v
"""

import json
import time
import pytest
from pathlib import Path
from unittest.mock import patch

from backend.validator import Lesson, Section, Source
from backend import storage


# ─── Fixture: a minimal valid Lesson object ───────────────────────────────────

@pytest.fixture
def sample_lesson() -> Lesson:
    """A fully valid Lesson object for testing."""
    sections = [
        Section(
            heading=f"Section {i}",
            narration=f"Narration for section {i}. Written for the ear.",
            slide_content=f"Key point {i}",
        )
        for i in range(1, 5)
    ]
    sources = [
        Source(title="Example Source", url="https://example.com"),
    ]
    return Lesson(
        title="Test Lesson",
        topic="testing",
        sections=sections,
        sources=sources,
    )


# ─── Tests ────────────────────────────────────────────────────────────────────

class TestSaveAndLoad:
    """Round-trip tests: save a lesson and load it back."""

    def test_save_creates_json_file(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "testing")
            assert (tmp_path / filename).exists()

    def test_saved_file_is_valid_json(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "testing")
            with open(tmp_path / filename) as f:
                data = json.load(f)
            assert data["title"] == "Test Lesson"

    def test_load_returns_lesson_object(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "testing")
            loaded = storage.load_lesson(filename)
            assert isinstance(loaded, Lesson)
            assert loaded.title == "Test Lesson"

    def test_round_trip_preserves_sections(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "testing")
            loaded = storage.load_lesson(filename)
            assert len(loaded.sections) == 4
            assert loaded.sections[0].heading == "Section 1"

    def test_round_trip_preserves_sources(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "testing")
            loaded = storage.load_lesson(filename)
            assert loaded.sources[0].url == "https://example.com"

    def test_filename_contains_slug(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "Machine Learning!")
            assert "machine_learning" in filename

    def test_filename_ends_with_json(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "testing")
            assert filename.endswith(".json")


class TestLoadErrors:
    """Test that load_lesson raises appropriate errors."""

    def test_load_nonexistent_file_raises(self, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            with pytest.raises(FileNotFoundError):
                storage.load_lesson("nonexistent_file.json")

    def test_load_corrupted_file_raises(self, tmp_path):
        bad_file = tmp_path / "corrupt.json"
        bad_file.write_text("not valid json at all {{{")
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            with pytest.raises(ValueError):
                storage.load_lesson("corrupt.json")

    def test_path_traversal_is_blocked(self, tmp_path):
        """Security test: path traversal should not escape the lessons directory."""
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            with pytest.raises(FileNotFoundError):
                storage.load_lesson("../backend/main.py")


class TestListSavedLessons:
    """Test the listing of saved lessons."""

    def test_empty_dir_returns_empty_list(self, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            result = storage.list_saved_lessons()
            assert result == []

    def test_saved_lesson_appears_in_list(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            storage.save_lesson(sample_lesson, "testing")
            results = storage.list_saved_lessons()
            assert len(results) == 1
            assert results[0]["title"] == "Test Lesson"

    def test_corrupted_file_skipped_in_list(self, tmp_path):
        """Corrupted files should be silently skipped in the list."""
        (tmp_path / "bad.json").write_text("not json")
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            results = storage.list_saved_lessons()
            assert results == []

    def test_multiple_lessons_in_list(self, sample_lesson, tmp_path):
        """Saving multiple lessons should return all of them in the list."""
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            storage.save_lesson(sample_lesson, "topic one")
            storage.save_lesson(sample_lesson, "topic two")
            results = storage.list_saved_lessons()
            assert len(results) == 2

    def test_list_contains_filename_key(self, sample_lesson, tmp_path):
        """Each item in the list must have a filename key for loading."""
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            storage.save_lesson(sample_lesson, "testing")
            results = storage.list_saved_lessons()
            assert "filename" in results[0]
            assert results[0]["filename"].endswith(".json")

    def test_list_contains_topic_key(self, sample_lesson, tmp_path):
        """Each item in the list must have a topic key for display."""
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            storage.save_lesson(sample_lesson, "testing")
            results = storage.list_saved_lessons()
            assert "topic" in results[0]
            assert results[0]["topic"] == "testing"


class TestDeleteLesson:
    """Test deleting lessons from disk."""

    def test_delete_existing_file_returns_true(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "testing")
            assert storage.delete_lesson(filename) is True

    def test_delete_removes_file_from_disk(self, sample_lesson, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            filename = storage.save_lesson(sample_lesson, "testing")
            storage.delete_lesson(filename)
            assert not (tmp_path / filename).exists()

    def test_delete_nonexistent_file_returns_false(self, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            assert storage.delete_lesson("does_not_exist.json") is False

    def test_delete_blocks_path_traversal(self, tmp_path):
        with patch.object(storage, "LESSONS_DIR", tmp_path):
            assert storage.delete_lesson("../secret.json") is False
