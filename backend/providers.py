from __future__ import annotations

import os
from dataclasses import dataclass

from .config import refresh_project_environment


@dataclass(frozen=True)
class ModelProvider:
    name: str
    key_env: str
    api_url: str
    model: str
    token_field: str


MODEL_PROVIDERS = {
    "groq": ModelProvider(
        name="Groq",
        key_env="GROQ_API_KEY",
        api_url="https://api.groq.com/openai/v1/chat/completions",
        model="openai/gpt-oss-20b",
        token_field="max_completion_tokens",
    ),
    "mistral": ModelProvider(
        name="Mistral",
        key_env="MISTRAL_API_KEY",
        api_url="https://api.mistral.ai/v1/chat/completions",
        model="mistral-small-latest",
        token_field="max_tokens",
    ),
    "cerebras": ModelProvider(
        name="Cerebras",
        key_env="CEREBRAS_API_KEY",
        api_url="https://api.cerebras.ai/v1/chat/completions",
        model="qwen-3.8-27b",
        token_field="max_completion_tokens",
    ),
    "gemini": ModelProvider(
        name="Gemini",
        key_env="GEMINI_API_KEY",
        api_url="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        model="gemini-3.8-flash",
        token_field="max_tokens",
    ),
}

ROLE_PROVIDER_ENV = {
    "research_analyst": ("RESEARCH_ANALYST_PROVIDER", "groq"),
    "lesson_designer": ("LESSON_DESIGNER_PROVIDER", "mistral"),
    "slide_designer": ("SLIDE_DESIGNER_PROVIDER", "cerebras"),
    "presentation_writer": ("PRESENTATION_WRITER_PROVIDER", "mistral"),
    "assessment_writer": ("ASSESSMENT_WRITER_PROVIDER", "cerebras"),
}


def configured_providers_for_role(role: str) -> list[tuple[ModelProvider, str]]:
    """Return configured providers with Groq as primary, and Gemini/others as fallback."""
    refresh_project_environment()
    try:
        preference_env, default_provider = ROLE_PROVIDER_ENV[role]
    except KeyError as exc:
        raise ValueError(f"Unknown AI agent role: {role}") from exc

    configured_preference = os.environ.get(preference_env, "").strip().lower()
    # Groq is the default primary provider; Gemini serves as fallback
    preferred_name = configured_preference or "groq"
    if preferred_name not in MODEL_PROVIDERS:
        allowed = ", ".join(sorted(MODEL_PROVIDERS))
        raise ValueError(
            f"{preference_env} must be one of: {allowed}."
        )

    # Groq first, then Gemini fallback, then remaining providers
    fallback_priority = ["groq", "gemini", "mistral", "cerebras"]
    ordered_names = [preferred_name] + [
        name for name in fallback_priority if name != preferred_name
    ]

    return [
        (provider, api_key)
        for name in ordered_names
        if (api_key := os.environ.get(MODEL_PROVIDERS[name].key_env, "").strip())
        for provider in [MODEL_PROVIDERS[name]]
    ]
