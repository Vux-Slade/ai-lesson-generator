"""
test_api.py — Integration tests for FastAPI endpoints.

WHY these tests:
- Tests the HTTP layer directly using FastAPI TestClient (powered by httpx).
- Verifies status codes, response shapes, input validation, and error handling.
- Mocking is used for generate to avoid live AI calls.
"""

import pytest
from io import BytesIO
from unittest.mock import patch
from fastapi.testclient import TestClient
from pptx import Presentation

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
        assert "gemini_api_key_configured" in data
        assert "mistral_api_key_configured" in data
        assert "cerebras_api_key_configured" in data
        assert "zenserp_api_key_configured" in data

    def test_health_requires_single_api_key_setting(self, monkeypatch):
        monkeypatch.delenv("GROQ_API_KEY", raising=False)
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        monkeypatch.setenv("GROQ_API_KEYS", "key-one,key-two")
        monkeypatch.setenv("MISTRAL_API_KEY", "mistral-key")
        monkeypatch.delenv("CEREBRAS_API_KEY", raising=False)

        response = client.get("/api/health")

        assert response.status_code == 200
        assert response.json()["api_key_configured"] is False
        assert response.json()["gemini_api_key_configured"] is False
        assert response.json()["mistral_api_key_configured"] is True
        assert response.json()["cerebras_api_key_configured"] is False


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

    def test_generate_automatically_uses_research_workflow(self):
        mock_lesson = make_valid_lesson()
        with patch("backend.main.generate_lesson", return_value=mock_lesson) as generate:
            response = client.post("/api/generate", json={"topic": "API Testing"})

        assert response.status_code == 200
        assert generate.call_args.args == ("API Testing", None, "ted_talk")

    def test_generate_returns_role_failure_details(self):
        with patch(
            "backend.main.generate_lesson",
            side_effect=ValueError("The Groq quiz writer returned no response text."),
        ):
            response = client.post("/api/generate", json={"topic": "API Testing"})

        assert response.status_code == 422
        assert "quiz writer returned no response text" in response.json()["detail"]

    def test_generate_maps_unexpected_runtime_error_to_gateway_error(self):
        with patch(
            "backend.main.generate_lesson",
            side_effect=RuntimeError("Mistral returned a malformed response."),
        ):
            response = client.post("/api/generate", json={"topic": "API Testing"})

        assert response.status_code == 502


class TestGenerationWorkflowApi:
    def test_start_workflow_returns_progress_and_completed_package(self):
        lesson = make_valid_lesson()

        def fake_generate(**kwargs):
            kwargs["on_stage"]("research", "in_progress", "Researching.")
            kwargs["on_stage"]("research", "completed", "Found sources.")
            return lesson

        with patch(
            "backend.orchestration.generate_learning_package",
            side_effect=fake_generate,
        ) as generate, patch(
            "backend.orchestration.save_lesson",
            return_value="api_testing_1.json",
        ):
            response = client.post(
                "/api/workflows",
                json={
                    "topic": "API Testing",
                    "educational_level": "Graduate",
                    "learning_objectives": ["Explain the workflow"],
                },
            )

        assert response.status_code == 202
        started = response.json()
        assert started["status"] == "queued"
        status_response = client.get(started["status_url"])
        assert status_response.status_code == 200
        status = status_response.json()
        assert status["status"] == "completed"
        assert status["stages"]["research"] == "completed"
        assert status["lesson"]["title"] == lesson.title
        assert status["saved_filename"] == "api_testing_1.json"
        assert generate.call_args.kwargs["educational_level"] == "Graduate"
        assert generate.call_args.kwargs["learning_objectives"] == ["Explain the workflow"]

    def test_workflow_status_returns_404_for_unknown_id(self):
        response = client.get("/api/workflows/not-a-real-workflow")

        assert response.status_code == 404

    def test_workflow_rejects_too_many_objectives(self):
        response = client.post(
            "/api/workflows",
            json={
                "topic": "API Testing",
                "learning_objectives": [f"Objective {index}" for index in range(9)],
            },
        )

        assert response.status_code == 422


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


class TestVideoApi:
    def test_render_video_returns_metadata(self, tmp_path):
        lesson = make_valid_lesson()
        expected = {
            "filename": "api_testing.mp4",
            "path": str(tmp_path / "api_testing.mp4"),
            "url": "/api/video/api_testing.mp4",
            "title": lesson.title,
            "topic": lesson.topic,
            "duration_seconds": 23,
        }
        with patch("backend.main.VIDEOS_DIR", tmp_path), patch(
            "backend.main.render_lesson_video", return_value=expected
        ):
            response = client.post(
                "/api/video/render",
                json={"lesson": lesson.model_dump()},
            )

        assert response.status_code == 200
        assert response.json() == expected

    def test_render_video_rejects_invalid_lesson(self):
        response = client.post("/api/video/render", json={"lesson": {"bad": "data"}})
        assert response.status_code == 400
        assert "Invalid lesson payload" in response.json()["detail"]

    def test_get_video_returns_mp4(self, tmp_path):
        video_file = tmp_path / "lesson.mp4"
        video_file.write_bytes(b"test video bytes")
        with patch("backend.main.VIDEOS_DIR", tmp_path):
            response = client.get("/api/video/lesson.mp4")

        assert response.status_code == 200
        assert response.headers["content-type"] == "video/mp4"
        assert response.content == b"test video bytes"


class TestSlideDownloadApi:
    def test_download_slides_returns_valid_powerpoint(self):
        lesson = make_valid_lesson()
        response = client.post(
            "/api/slides/pptx",
            json={"lesson": lesson.model_dump()},
        )

        assert response.status_code == 200
        assert response.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        )
        assert "api_testing_slides.pptx" in response.headers["content-disposition"]
        presentation = Presentation(BytesIO(response.content))
        assert len(presentation.slides) == len(lesson.sections) + 2
        slide_text = " ".join(
            shape.text
            for slide in presentation.slides
            for shape in slide.shapes
            if shape.has_text_frame
        )
        assert lesson.topic in slide_text
        assert lesson.sections[0].heading in slide_text

    def test_download_slides_rejects_invalid_lesson(self):
        response = client.post("/api/slides/pptx", json={"lesson": {"bad": "data"}})

        assert response.status_code == 400
        assert "Invalid lesson payload" in response.json()["detail"]
