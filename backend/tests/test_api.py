"""
test_api.py — Integration tests for FastAPI endpoints.

WHY these tests:
- Tests the HTTP layer directly using FastAPI TestClient (powered by httpx).
- Verifies status codes, response shapes, input validation, and error handling.
- Mocking is used for generate to avoid live AI calls.
"""

import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient

from backend.main import app
from backend.validator import Lesson, Section, Source

client = TestClient(app)


def make_valid_lesson() -> Lesson:
    return Lesson(
        title="Test Lesson API",
        topic="API Testing",
        sections=[
            Section(
                heading=f"Section {i}",
                narration=f"Narration text for section {i}.",
                slide_content=f"Slide content {i}."
            )
            for i in range(1, 5)
        ],
        sources=[
            Source(title="Test Source", url="https://example.com")
        ]
    )


class TestHealthEndpoint:
    def test_health_returns_200(self):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "api_key_configured" in data


class TestFrontendRootEndpoint:
    def test_root_returns_html(self):
        response = client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers.get("content-type", "")


class TestGenerateValidation:
    def test_empty_topic_returns_400(self):
        response = client.post("/api/generate", json={"topic": "   "})
        assert response.status_code == 400
        assert "Topic must not be empty" in response.json()["detail"]

    def test_long_topic_returns_400(self):
        response = client.post("/api/generate", json={"topic": "x" * 501})
        assert response.status_code == 400
        assert "too long" in response.json()["detail"]

    def test_generate_success_mocked(self):
        mock_lesson = make_valid_lesson()
        with patch("backend.main.generate_lesson", return_value=mock_lesson):
            response = client.post("/api/generate", json={"topic": "API Testing"})
            assert response.status_code == 200
            data = response.json()
            assert data["title"] == "Test Lesson API"
            assert len(data["sections"]) == 4


class TestSaveAndLoadApi:
    def test_save_valid_lesson_returns_200(self, tmp_path):
        lesson = make_valid_lesson()
        with patch("backend.storage.LESSONS_DIR", tmp_path):
            response = client.post(
                "/api/save",
                json={"lesson": lesson.model_dump(), "topic": "API Testing"}
            )
            assert response.status_code == 200
            data = response.json()
            assert "filename" in data
            assert data["filename"].endswith(".json")

    def test_save_invalid_lesson_returns_400(self):
        response = client.post(
            "/api/save",
            json={"lesson": {"bad": "data"}, "topic": "API Testing"}
        )
        assert response.status_code == 400
        assert "Could not save lesson" in response.json()["detail"]

    def test_load_nonexistent_lesson_returns_404(self, tmp_path):
        with patch("backend.storage.LESSONS_DIR", tmp_path):
            response = client.get("/api/load/nonexistent_file_999.json")
            assert response.status_code == 404

    def test_load_existing_lesson_returns_200(self, tmp_path):
        lesson = make_valid_lesson()
        with patch("backend.storage.LESSONS_DIR", tmp_path):
            save_resp = client.post(
                "/api/save",
                json={"lesson": lesson.model_dump(), "topic": "API Testing"}
            )
            filename = save_resp.json()["filename"]

            load_resp = client.get(f"/api/load/{filename}")
            assert load_resp.status_code == 200
            assert load_resp.json()["title"] == "Test Lesson API"


class TestLessonsListAndDeleteApi:
    def test_lessons_list_returns_200(self, tmp_path):
        with patch("backend.storage.LESSONS_DIR", tmp_path):
            response = client.get("/api/lessons")
            assert response.status_code == 200
            assert isinstance(response.json(), list)

    def test_delete_lesson_returns_200(self, tmp_path):
        lesson = make_valid_lesson()
        with patch("backend.storage.LESSONS_DIR", tmp_path):
            save_resp = client.post(
                "/api/save",
                json={"lesson": lesson.model_dump(), "topic": "API Testing"}
            )
            filename = save_resp.json()["filename"]

            del_resp = client.delete(f"/api/lessons/{filename}")
            assert del_resp.status_code == 200
            assert "deleted successfully" in del_resp.json()["message"]

    def test_delete_nonexistent_returns_404(self, tmp_path):
        with patch("backend.storage.LESSONS_DIR", tmp_path):
            response = client.delete("/api/lessons/not_real.json")
            assert response.status_code == 404

