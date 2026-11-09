import json
from unittest.mock import patch

import pytest

from backend.lesson_gen import (
    AUTHORING_PROVIDERS,
    _configured_authoring_providers,
    _fetch_wikipedia_pages,
    _get_api_key,
    _request_groq,
    generate_lesson,
)


def make_quiz():
    return [
        {
            "question": f"Question {index}?",
            "options": ["A", "B", "C", "D"],
            "correct_index": 0,
            "explanation": "A is correct because it matches the lesson.",
        }
        for index in range(1, 5)
    ]

def make_research():
    return {
        "research_summary": "Research summary based on the listed sources.",
        "sources": [
            {"title": f"Research source {index}", "url": f"https://example.com/{index}"}
            for index in range(1, 4)
        ],
    }


def make_lesson():
    return {
        "title": "Test lesson",
        "topic": "Testing",
        "sections": [
            {
                "heading": f"Section {i}",
                "narration": f"Narration for section {i}.",
                "slide_content": f"Key point {i}.",
            }
            for i in range(1, 6)
        ],
        "sources": [{"title": "Model invented source", "url": "https://fake.example"}],
        "quiz": make_quiz(),
    }


def make_wikipedia_response():
    return {
        "query": {
            "pages": {
                "10": {"pageid": 10, "title": "Testing one", "extract": "Extract one."},
                "20": {"pageid": 20, "title": "Testing two", "extract": "Extract two."},
            }
        }
    }


def test_generation_automatically_searches_and_uses_mistral_authoring(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("MISTRAL_API_KEY", "mistral-test-key")
    monkeypatch.delenv("CEREBRAS_API_KEY", raising=False)
    with patch("backend.lesson_gen._get_api_key", return_value="groq-test-key"), patch(
        "backend.lesson_gen._request_groq",
        side_effect=[json.dumps(make_research()), json.dumps(make_lesson())],
    ) as provider_request, patch(
        "backend.lesson_gen._fetch_wikipedia_pages",
        return_value={"pages": [
            {"title": "Testing one", "url": "https://en.wikipedia.org/?curid=10", "extract": "Extract one."},
            {"title": "Testing two", "url": "https://en.wikipedia.org/?curid=20", "extract": "Extract two."},
        ]},
    ):
        lesson = generate_lesson("Testing")

    assert len(lesson.sections) == 5
    assert len(lesson.quiz) == 4
    assert lesson.sections[0].slide_content == "Key point 1."
    assert [source.title for source in lesson.sources[-2:]] == [
        "Testing one",
        "Testing two",
    ]
    assert [source.url for source in lesson.sources] == [
        "https://example.com/1",
        "https://example.com/2",
        "https://example.com/3",
        "https://en.wikipedia.org/?curid=10",
        "https://en.wikipedia.org/?curid=20",
    ]
    assert provider_request.call_count == 2
    assert provider_request.call_args_list[0].kwargs["use_browser_search"] is True
    assert provider_request.call_args_list[1].kwargs["provider"] == "Mistral"
    assert provider_request.call_args_list[1].kwargs["api_url"] == AUTHORING_PROVIDERS[0][2]
    assert provider_request.call_args_list[1].args[1] == "mistral-test-key"
    assert "Extract one." in provider_request.call_args_list[1].args[0]
    assert "Research summary based on the listed sources." in provider_request.call_args_list[1].args[0]


def test_generation_uses_cerebras_when_mistral_is_not_configured(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.setenv("CEREBRAS_API_KEY", "cerebras-test-key")

    with patch("backend.lesson_gen._get_api_key", return_value="groq-test-key"), patch(
        "backend.lesson_gen._request_groq",
        side_effect=[json.dumps(make_research()), json.dumps(make_lesson())],
    ) as provider_request, patch(
        "backend.lesson_gen._fetch_wikipedia_pages",
        return_value={"pages": [{"title": "Testing", "url": "https://en.wikipedia.org/?curid=10", "extract": "Extract."}]},
    ):
        generate_lesson("Testing")

    author_call = provider_request.call_args_list[1]
    assert author_call.kwargs["provider"] == "Cerebras"
    assert author_call.kwargs["model"] == AUTHORING_PROVIDERS[1][3]
    assert author_call.args[1] == "cerebras-test-key"


def test_generation_falls_back_to_cerebras_when_mistral_fails(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("MISTRAL_API_KEY", "mistral-test-key")
    monkeypatch.setenv("CEREBRAS_API_KEY", "cerebras-test-key")
    with patch("backend.lesson_gen._get_api_key", return_value="groq-test-key"), patch(
        "backend.lesson_gen._request_groq",
        side_effect=[
            json.dumps(make_research()),
            RuntimeError("Mistral rate limit reached"),
            json.dumps(make_lesson()),
        ],
    ) as provider_request, patch(
        "backend.lesson_gen._fetch_wikipedia_pages",
        return_value={"pages": [{"title": "Testing", "url": "https://en.wikipedia.org/?curid=10", "extract": "Extract."}]},
    ):
        lesson = generate_lesson("Testing")

    assert lesson.title == "Test lesson"
    assert provider_request.call_args_list[1].kwargs["provider"] == "Mistral"
    assert provider_request.call_args_list[2].kwargs["provider"] == "Cerebras"


def test_generation_uses_groq_for_authoring_when_no_alternates_configured(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("CEREBRAS_API_KEY", raising=False)
    with patch("backend.lesson_gen._get_api_key", return_value="groq-test-key"), patch(
        "backend.lesson_gen._request_groq",
        side_effect=[json.dumps(make_research()), json.dumps(make_lesson())],
    ) as provider_request, patch(
        "backend.lesson_gen._fetch_wikipedia_pages",
        return_value={"pages": [{"title": "Testing", "url": "https://en.wikipedia.org/?curid=10", "extract": "Extract."}]},
    ):
        generate_lesson("Testing")

    assert provider_request.call_args_list[1].kwargs["provider"] == "Groq"
    assert provider_request.call_args_list[1].args[1] == "groq-test-key"


def test_generation_uses_gemini_without_calling_groq_search(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.delenv("CEREBRAS_API_KEY", raising=False)
    with patch(
        "backend.lesson_gen._get_api_key",
        side_effect=EnvironmentError("Groq key is not configured."),
    ), patch(
        "backend.lesson_gen._request_groq",
        return_value=json.dumps(make_lesson()),
    ) as provider_request, patch(
        "backend.lesson_gen._fetch_wikipedia_pages",
        return_value={
            "pages": [
                {
                    "title": "Testing",
                    "url": "https://en.wikipedia.org/?curid=10",
                    "extract": "Extract.",
                }
            ]
        },
    ):
        lesson = generate_lesson("Testing")

    assert lesson.title == "Test lesson"
    assert provider_request.call_count == 1
    assert provider_request.call_args.args[1] == "gemini-test-key"
    assert provider_request.call_args.kwargs["provider"] == "Gemini"
    assert provider_request.call_args.kwargs["model"] == "gemini-3.8-flash"
    assert provider_request.call_args.kwargs.get("use_browser_search", False) is False


def test_generation_uses_wikipedia_when_groq_search_is_rate_limited(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.setenv("CEREBRAS_API_KEY", "cerebras-test-key")
    with patch("backend.lesson_gen._get_api_key", return_value="groq-test-key"), patch(
        "backend.lesson_gen._request_groq",
        side_effect=[
            RuntimeError("Groq rate limit reached during web research"),
            json.dumps(make_lesson()),
        ],
    ) as provider_request, patch(
        "backend.lesson_gen._fetch_wikipedia_pages",
        return_value={"pages": [{"title": "Testing", "url": "https://en.wikipedia.org/?curid=10", "extract": "Extract."}]},
    ):
        lesson = generate_lesson("Testing")

    assert lesson.sources[0].url == "https://en.wikipedia.org/?curid=10"
    assert provider_request.call_args_list[1].kwargs["provider"] == "Cerebras"


def test_configured_authoring_providers_only_returns_nonempty_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("MISTRAL_API_KEY", "  ")
    monkeypatch.setenv("CEREBRAS_API_KEY", "cerebras-key")

    providers = _configured_authoring_providers()

    assert [provider[0] for provider in providers] == ["Cerebras"]
    assert providers[0][-1] == "cerebras-key"


def test_wikipedia_search_uses_public_api_and_returns_real_page_links():
    class FakeResponse:
        ok = True

        def json(self):
            return make_wikipedia_response()

    with patch("backend.lesson_gen.requests.get", return_value=FakeResponse()) as get:
        pages = _fetch_wikipedia_pages("Testing")

    assert get.call_args.args[0] == "https://en.wikipedia.org/w/api.php"
    assert get.call_args.kwargs["params"]["gsrsearch"] == "Testing"
    assert pages["pages"][0]["url"] == "https://en.wikipedia.org/?curid=10"


def test_wikipedia_http_failure_is_reported():
    class FakeResponse:
        ok = False
        status_code = 503

    with patch("backend.lesson_gen.requests.get", return_value=FakeResponse()):
        with pytest.raises(ConnectionError, match="Wikipedia research returned HTTP 503"):
            _fetch_wikipedia_pages("Testing")


@pytest.mark.parametrize(
    ("choice", "message"),
    [
        (
            {"finish_reason": "length", "message": {"content": None}},
            "lesson writer response was cut off",
        ),
        (
            {"finish_reason": "stop", "message": {"content": None}},
            "lesson writer returned no response text",
        ),
    ],
)
def test_groq_empty_or_truncated_response_has_actionable_error(choice, message):
    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"choices": [choice]}

    with patch("backend.lesson_gen.requests.post", return_value=FakeResponse()) as post:
        with pytest.raises(ValueError, match=message):
            _request_groq("Return JSON.", "test-key")

    assert post.call_args.kwargs["json"]["response_format"] == {"type": "json_object"}
    assert "max_completion_tokens" in post.call_args.kwargs["json"]


def test_groq_browser_search_uses_tool_without_json_mode():
    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    with patch("backend.lesson_gen.requests.post", return_value=FakeResponse()) as post:
        _request_groq(
            "Search and return JSON.",
            "test-key",
            role="web research agent",
            use_browser_search=True,
        )

    payload = post.call_args.kwargs["json"]
    assert payload["tools"] == [{"type": "browser_search"}]
    assert payload["tool_choice"] == "required"
    assert "response_format" not in payload


def test_groq_structured_agent_uses_strict_json_schema():
    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    schema = {
        "type": "object",
        "properties": {"summary": {"type": "string"}},
        "required": ["summary"],
        "additionalProperties": False,
    }
    with patch("backend.lesson_gen.requests.post", return_value=FakeResponse()) as post:
        _request_groq(
            "Summarize.",
            "test-key",
            role="Wikipedia researcher",
            response_schema=schema,
        )

    assert post.call_args.kwargs["json"]["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "Wikipedia_researcher",
            "strict": True,
            "schema": schema,
        },
    }


def test_compatible_provider_uses_its_endpoint_model_and_token_field():
    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    with patch("backend.lesson_gen.requests.post", return_value=FakeResponse()) as post:
        _request_groq(
            "Return JSON.",
            "mistral-test-key",
            role="lesson author",
            api_url=AUTHORING_PROVIDERS[0][2],
            model=AUTHORING_PROVIDERS[0][3],
            provider="Mistral",
            max_token_field=AUTHORING_PROVIDERS[0][4],
        )

    assert post.call_args.args[0] == "https://api.mistral.ai/v1/chat/completions"
    payload = post.call_args.kwargs["json"]
    assert payload["model"] == "mistral-small-latest"
    assert payload["max_tokens"] == 4096
    assert payload["response_format"] == {"type": "json_object"}


def test_gemini_uses_official_openai_compatible_endpoint():
    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    with patch("backend.lesson_gen.requests.post", return_value=FakeResponse()) as post:
        _request_groq(
            "Return JSON.",
            "gemini-test-key",
            role="lesson writer",
            api_url=(
                "https://generativelanguage.googleapis.com/v1beta/openai/"
                "chat/completions"
            ),
            model="gemini-3.8-flash",
            provider="Gemini",
            max_token_field="max_tokens",
        )

    assert post.call_args.args[0] == (
        "https://generativelanguage.googleapis.com/v1beta/openai/"
        "chat/completions"
    )
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer gemini-test-key"
    payload = post.call_args.kwargs["json"]
    assert payload["model"] == "gemini-3.8-flash"
    assert payload["max_tokens"] == 4096
    assert payload["response_format"] == {"type": "json_object"}
    assert post.call_args.kwargs["timeout"] == (10, 180)


def test_non_gemini_provider_keeps_default_request_timeout():
    class FakeResponse:
        status_code = 200
        ok = True

        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    with patch("backend.lesson_gen.requests.post", return_value=FakeResponse()) as post:
        _request_groq(
            "Return JSON.",
            "groq-test-key",
            provider="Groq",
        )

    assert post.call_args.kwargs["timeout"] == (10, 60)


def test_groq_rate_limit_reports_role_provider_details_and_does_not_wait_or_retry():
    class FakeResponse:
        status_code = 429
        ok = False
        text = '{"error":{"message":"TPM limit reached"}}'
        headers = {"x-ratelimit-reset-tokens": "42s"}

    with patch("backend.lesson_gen.requests.post", return_value=FakeResponse()) as post, patch(
        "backend.lesson_gen.time.sleep"
    ) as sleep:
        with pytest.raises(RuntimeError) as error:
            _request_groq(
                "Write the slides.",
                "test-key",
                role="slide designer",
                response_schema={"type": "object"},
            )

    message = str(error.value)
    assert "slide designer" in message
    assert "TPM limit reached" in message
    assert "42s" in message
    assert "Groq" in message
    assert "Retry after 42s" in message
    post.assert_called_once()
    sleep.assert_not_called()


def test_groq_api_key_loader_uses_single_configured_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "single-key")
    monkeypatch.setenv("GROQ_API_KEYS", "ignored-key-one,ignored-key-two")

    assert _get_api_key() == "single-key"


def test_groq_http_error_identifies_failing_agent_role():
    class FakeResponse:
        status_code = 400
        ok = False
        text = '{"error":{"message":"tool not available"}}'

    with patch("backend.lesson_gen.requests.post", return_value=FakeResponse()):
        with pytest.raises(RuntimeError, match="web research agent.*400"):
            _request_groq(
                "Search and return JSON.",
                "test-key",
                role="web research agent",
                use_browser_search=True,
            )
