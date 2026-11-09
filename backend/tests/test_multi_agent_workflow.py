import json
import threading
from unittest.mock import patch

import pytest

from backend import orchestration, research
from backend.agents import (
    ResearchAnalysis,
    _call_agent,
    analyze_research,
)
from backend.providers import configured_providers_for_role
from backend.validator import (
    AssessmentQuestion,
    Lesson,
    Section,
    SlideSpec,
    Source,
)


def make_lesson() -> Lesson:
    objectives = [
        "Define the core concept",
        "Explain the underlying mechanism",
        "Apply the concept to an example",
    ]
    return Lesson(
        title="Workflow lesson",
        topic="Workflow testing",
        educational_level="Undergraduate",
        learning_objectives=objectives,
        sections=[
            Section(
                heading=f"Section {index}",
                narration=f"Narration for section {index}.",
                slide_content=f"Key point {index}.\nSecond point {index}.",
            )
            for index in range(4)
        ],
        sources=[Source(title="Research source", url="https://example.com")],
        quiz=[
            {
                "question": "Which option explains the core idea?",
                "options": ["Correct", "Incorrect"],
                "correct_index": 0,
                "explanation": "The first option matches the lesson.",
            }
        ],
    )


def test_provider_routing_prefers_the_configured_role_provider(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.setenv("MISTRAL_API_KEY", "mistral-test")
    monkeypatch.setenv("CEREBRAS_API_KEY", "cerebras-test")

    providers = configured_providers_for_role("lesson_designer")

    assert [provider.name for provider, _ in providers] == [
        "Mistral",
        "Groq",
        "Cerebras",
    ]


def test_provider_routing_prefers_configured_gemini_without_role_overrides(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.delenv("RESEARCH_ANALYST_PROVIDER", raising=False)

    providers = configured_providers_for_role("research_analyst")

    assert [provider.name for provider, _ in providers] == ["Gemini"]
    assert providers[0][0].api_url == (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    )
    assert providers[0][0].model == "gemini-3.8-flash"


def test_explicit_role_provider_overrides_gemini_default(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.setenv("RESEARCH_ANALYST_PROVIDER", "groq")

    providers = configured_providers_for_role("research_analyst")

    assert [provider.name for provider, _ in providers] == ["Groq", "Gemini"]


def test_gemini_timeout_does_not_fall_back_to_groq(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.delenv("RESEARCH_ANALYST_PROVIDER", raising=False)

    with patch(
        "backend.agents._request_groq",
        side_effect=ConnectionError("The Gemini API request timed out."),
    ) as request:
        with pytest.raises(
            RuntimeError,
            match="Gemini-only mode is active, so no Groq fallback was attempted",
        ):
            _call_agent("research_analyst", "Return JSON.", 100)

    request.assert_called_once()
    assert request.call_args.kwargs["provider"] == "Gemini"
    assert request.call_args.kwargs["model"] == "gemini-3.5-flash-lite"


@pytest.mark.parametrize("role", ["research_analyst", "lesson_designer"])
def test_gemini_core_agents_use_flash_lite(role, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.delenv(f"{role.upper()}_PROVIDER", raising=False)

    with patch("backend.agents._request_groq", return_value="{}") as request:
        _call_agent(role, "Return JSON.", 100)

    assert request.call_args.kwargs["model"] == "gemini-3.5-flash-lite"


def test_provider_routing_rejects_unknown_provider_setting(monkeypatch):
    monkeypatch.setenv("SLIDE_DESIGNER_PROVIDER", "unknown")

    with pytest.raises(ValueError, match="SLIDE_DESIGNER_PROVIDER"):
        configured_providers_for_role("slide_designer")


def test_zenserp_search_uses_documented_endpoint_header_and_query():
    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {
                "organic": [
                    {
                        "title": "A useful source",
                        "url": "https://example.com/article",
                        "description": "Relevant result summary.",
                    }
                ]
            }

    with patch("backend.research.requests.get", return_value=FakeResponse()) as get:
        results = research.search_zenserp("Example topic", "zenserp-test-key")

    assert get.call_args.args[0] == "https://app.zenserp.com/api/v2/search"
    assert get.call_args.kwargs["params"] == {"q": "Example topic"}
    assert get.call_args.kwargs["headers"]["apikey"] == "zenserp-test-key"
    assert results == [
        {
            "title": "A useful source",
            "url": "https://example.com/article",
            "description": "Relevant result summary.",
        }
    ]


def test_gemini_key_skips_groq_web_search_and_reports_wikipedia_fallback(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.delenv("ZENSERP_API_KEY", raising=False)
    with patch("backend.research.requests.get") as groq_request:
        sources, warnings = research.collect_web_research("photosynthesis")

    assert sources == []
    assert any("using Wikipedia instead of Groq web search" in warning for warning in warnings)
    groq_request.assert_not_called()


def test_zenserp_network_failure_is_reported():
    import requests

    with patch(
        "backend.research.requests.get",
        side_effect=requests.exceptions.Timeout,
    ):
        with pytest.raises(ConnectionError, match="timed out"):
            research.search_zenserp("Example topic", "zenserp-test-key")


def test_page_fetch_extracts_text_and_excludes_script_content(monkeypatch):
    class FakeResponse:
        ok = True
        is_redirect = False
        is_permanent_redirect = False
        encoding = "utf-8"
        headers = {"content-type": "text/html; charset=utf-8"}

        def iter_content(self, chunk_size):
            yield (
                b"<html><title>Article title</title><script>hidden secret</script>"
                b"<body><p>Useful lesson content.</p></body></html>"
            )

        def close(self):
            pass

    monkeypatch.setattr(
        "backend.research.socket.getaddrinfo",
        lambda *args: [(None, None, None, None, ("8.8.8.8", 443))],
    )
    with patch("backend.research.requests.get", return_value=FakeResponse()):
        title, excerpt = research.fetch_page_excerpt("https://example.com/article")

    assert title == "Article title"
    assert "Useful lesson content." in excerpt
    assert "hidden secret" not in excerpt


def test_page_fetch_rejects_private_redirect(monkeypatch):
    class RedirectResponse:
        is_redirect = True
        is_permanent_redirect = False
        headers = {"location": "http://127.0.0.1/private"}

        def close(self):
            pass

    def fake_resolve(host, port):
        ip = "127.0.0.1" if host == "127.0.0.1" else "8.8.8.8"
        return [(None, None, None, None, (ip, port))]

    monkeypatch.setattr("backend.research.socket.getaddrinfo", fake_resolve)
    with patch("backend.research.requests.get", return_value=RedirectResponse()) as get:
        assert research.fetch_page_excerpt("https://example.com/article") == (None, "")
    get.assert_called_once()


def test_research_analyst_rejects_unretrieved_source_urls(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "groq-test")
    monkeypatch.setattr(
        "backend.agents._request_groq",
        lambda *args, **kwargs: json.dumps(
            {
                "key_points": [
                    {
                        "statement": f"Evidence point {index}",
                        "source_urls": ["https://invented.example"],
                        "confidence": "high",
                    }
                    for index in range(3)
                ],
                "learning_objectives": [
                    "Define the topic",
                    "Explain the mechanism",
                    "Apply the idea",
                ],
                "uncertainties": [],
            }
        ),
    )

    with pytest.raises(ValueError, match="not returned by the researcher"):
        analyze_research(
            "Topic",
            "Undergraduate",
            [],
            None,
            [Source(title="Known source", url="https://example.com")],
        )


def test_full_workflow_builds_package_and_reports_all_stages(monkeypatch):
    lesson = make_lesson()
    analysis = ResearchAnalysis(
        key_points=[
            {
                "statement": f"Evidence point {index}",
                "source_urls": ["https://example.com"],
                "confidence": "high",
            }
            for index in range(3)
        ],
        learning_objectives=lesson.learning_objectives,
        uncertainties=[],
    )
    stage_events = []
    ready_packages = []
    monkeypatch.setattr(
        orchestration,
        "collect_web_research",
        lambda topic: (
            [Source(title="Research source", url="https://example.com")],
            ["Zenserp was not configured."],
        ),
    )
    monkeypatch.setattr(orchestration, "collect_wikipedia_research", lambda topic: [])
    monkeypatch.setattr(orchestration, "analyze_research", lambda *args: analysis)
    monkeypatch.setattr(orchestration, "design_lesson", lambda *args: lesson)

    def create_slides_after_lesson_is_published(lesson):
        assert ready_packages
        return [
            SlideSpec(
                section_index=index,
                title=f"Designed slide {index}",
                bullets=[f"Slide point {index}"],
            )
            for index in range(len(lesson.sections))
        ]

    monkeypatch.setattr(
        orchestration,
        "design_slides",
        create_slides_after_lesson_is_published,
    )
    package = orchestration.generate_learning_package(
        topic="Workflow testing",
        educational_level="Undergraduate",
        learning_objectives=[],
        user_script=None,
        persona="ted_talk",
        on_stage=lambda *event: stage_events.append(event),
        on_lesson_ready=ready_packages.append,
    )

    assert len(ready_packages) == 1
    assert len(ready_packages[0].slides) == 4
    assert ready_packages[0].slides[0].title == "Section 0"
    assert len(package.sections) == 4
    assert len(package.slides) == 4
    assert len(package.presenter_notes) == 4
    assert package.presenter_notes[0].narration == lesson.sections[0].narration
    assert {item.question_type for item in package.assessments} == {"multiple_choice"}
    assert package.assessments[0].question == lesson.quiz[0].question
    assert len(package.quiz) == 1
    assert package.workflow_warnings == ["Zenserp was not configured."]
    assert {stage for stage, state, _ in stage_events if state == "completed"} == {
        "research",
        "analysis",
        "lesson",
        "slides",
        "presentation",
        "assessment",
    }


def test_workflow_manager_publishes_lesson_before_background_slide_design_finishes():
    manager = orchestration.WorkflowManager()
    workflow_id = manager.create()
    lesson = make_lesson()
    lesson_ready = threading.Event()
    finish_extras = threading.Event()

    def fake_generate(**kwargs):
        kwargs["on_lesson_ready"](lesson)
        lesson_ready.set()
        assert finish_extras.wait(timeout=5)
        return lesson

    with patch(
        "backend.orchestration.generate_learning_package",
        side_effect=fake_generate,
    ), patch(
        "backend.orchestration.save_lesson",
        return_value="workflow.json",
    ):
        worker = threading.Thread(
            target=manager.run,
            args=(workflow_id,),
            kwargs={
                "topic": lesson.topic,
                "educational_level": "Undergraduate",
                "learning_objectives": [],
                "user_script": None,
                "persona": "ted_talk",
            },
        )
        worker.start()
        try:
            assert lesson_ready.wait(timeout=5)
            status = manager.get(workflow_id)
            assert status is not None
            assert status["status"] == "running"
            assert status["lesson"]["title"] == lesson.title
        finally:
            finish_extras.set()
            worker.join(timeout=5)

    assert not worker.is_alive()
    assert manager.get(workflow_id)["status"] == "completed"


def test_slide_agent_failure_uses_local_slide_fallback(monkeypatch):
    lesson = make_lesson()
    analysis = ResearchAnalysis(
        key_points=[
            {
                "statement": f"Evidence point {index}",
                "source_urls": ["https://example.com"],
                "confidence": "high",
            }
            for index in range(3)
        ],
        learning_objectives=lesson.learning_objectives,
        uncertainties=[],
    )
    monkeypatch.setattr(
        orchestration,
        "collect_web_research",
        lambda topic: ([Source(title="Research source", url="https://example.com")], []),
    )
    monkeypatch.setattr(orchestration, "collect_wikipedia_research", lambda topic: [])
    monkeypatch.setattr(orchestration, "analyze_research", lambda *args: analysis)
    monkeypatch.setattr(orchestration, "design_lesson", lambda *args: lesson)
    monkeypatch.setattr(
        orchestration,
        "design_slides",
        lambda lesson: (_ for _ in ()).throw(RuntimeError("provider quota reached")),
    )

    package = orchestration.generate_learning_package(
        topic="Workflow testing",
        educational_level="Undergraduate",
    )

    assert package.slides[0].title == lesson.sections[0].heading
    assert len(package.assessments) == 1
    assert any("Slide agent failed" in item for item in package.workflow_warnings)


def _slides(lesson):
    return [
        SlideSpec(section_index=index, title=section.heading, bullets=["Point"])
        for index, section in enumerate(lesson.sections)
    ]
