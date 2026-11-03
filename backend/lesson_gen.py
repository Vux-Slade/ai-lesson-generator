"""
lesson_gen.py — Calls the Groq API to generate a structured lesson.

WHY Groq:
- Free tier with generous limits (no per-minute pain)
- Ultra-fast inference (LPU hardware)
- OpenAI-compatible REST API — simple and well-documented
- Permanent API keys (no expiry)
- Uses LLaMA 3.3 70B — highly capable open-source model

Key design decisions:
- Simple OpenAI-compatible POST to Groq's chat completions endpoint
- The prompt explicitly asks for JSON in our exact schema so the validator can pass it.
- We retry ONCE if the first response fails validation (handles transient weirdness).
- All errors are caught and re-raised with clear messages.
- The API key is loaded from environment variables ONLY — never hardcoded.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv

from .validator import Lesson, validate_lesson

# Load .env from the project root (parent of backend/)
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=True)

# Groq API — OpenAI-compatible, free tier, no key expiry
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL   = "openai/gpt-oss-20b"  # Clean, reliable, no chain-of-thought overhead


def _get_api_key() -> str:
    """Read the Groq API key from the environment. Raise a clear error if missing."""
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise EnvironmentError(
            "GROQ_API_KEY is not set. "
            "Get a free key at console.groq.com and add it to your .env file."
        )
    return key


PERSONA_STYLES = {
    "ted_talk": (
        "Teaching Persona: TED Talk Storyteller & Innovator. "
        "Open with an intriguing hook, paradox, or thought experiment. "
        "Use vivid, memorable analogies and conversational storytelling. "
        "Make the learner feel inspired and curious. "
        "Avoid dry textbook phrasing; make every sentence feel electric and engaging."
    ),
    "eli5": (
        "Teaching Persona: Casual Genius (Explain Like I'm 5 / Smart Teen). "
        "Zero academic pretension. Break down difficult concepts into humorous, relatable everyday metaphors "
        "(cooking recipes, Netflix algorithms, video games, traffic jams). "
        "Be witty, energetic, and crystal clear."
    ),
    "tech_lead": (
        "Teaching Persona: Silicon Valley Principal Engineer / Tech Lead. "
        "High-velocity, practical, and engineering-centric. "
        "Focus on how systems actually operate in production, architectural trade-offs, "
        "and why this topic matters to real-world software & modern industry."
    ),
    "exam_master": (
        "Teaching Persona: University Exam Master & Professor. "
        "Laser-focused on clarity, foundational definitions, step-by-step logic, "
        "common pitfalls students make, and high-yield exam takeaways."
    ),
}


def _build_prompt(topic: str, user_script: Optional[str], persona: Optional[str] = "ted_talk") -> str:
    """Build the prompt that tells the AI exactly what JSON structure to return."""
    persona_instruction = PERSONA_STYLES.get(persona or "ted_talk", PERSONA_STYLES["ted_talk"])

    script_instruction = ""
    if user_script and user_script.strip():
        script_instruction = f"""
The user has provided a script or outline. Use it as the backbone of the lesson.
Keep its key points and structure, but enrich it with accurate information.
Do not deviate from its main message.

USER SCRIPT:
{user_script.strip()}
"""

    return f"""You are an award-winning educator delivering a world-class lesson.

═══════════════════════════════════════════════════
YOUR TEACHING PERSONA — FOLLOW THIS STRICTLY:
{persona_instruction}

Every single section's narration MUST be written in this exact persona voice.
The tone, vocabulary, energy, and structure must all match this style.
DO NOT default to a neutral academic tone — commit fully to the persona above.
═══════════════════════════════════════════════════

Topic: {topic}
{script_instruction}

Return ONLY valid JSON — no markdown fences, no extra text — matching this exact schema:

{{
  "title": "A punchy, engaging lesson title that matches the persona style",
  "topic": "{topic}",
  "sections": [
    {{
      "heading": "Engaging section heading",
      "narration": "Text spoken aloud by the avatar. Written entirely in the persona voice above. Spoken English, conversational rhythm, short punchy sentences. Avoid raw URLs, asterisks, brackets, or symbols that sound strange when spoken aloud.",
      "slide_content": "Bullet points, key takeaways, or a short snippet displayed on the slide."
    }}
  ],
  "sources": [
    {{
      "title": "Name of a relevant source or reference",
      "url": "https://a-real-relevant-url.com"
    }}
  ],
  "quiz": [
    {{
      "question": "A clear multiple-choice question testing understanding of the lesson",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correct_index": 0,
      "explanation": "Clear explanation of why this answer is correct"
    }}
  ]
}}

Requirements:
- Minimum 4 sections (introduction with hook, 2+ core concept sections, conclusion/future perspective)
- Each section narration: 5-7 sentences, written in the persona voice — NOT generic academic prose
- At least 3 sources with plausible, relevant URLs
- 3 to 4 multiple-choice quiz questions directly testing concepts taught
- No markdown, no code fences in your response — pure JSON only

Return ONLY the JSON object. Nothing else."""


def generate_lesson(topic: str, user_script: Optional[str] = None, persona: Optional[str] = "ted_talk") -> Lesson:
    """
    Generate a lesson on the given topic using the Groq API.

    Args:
        topic:       The topic the user entered.
        user_script: Optional script/outline pasted by the user.
        persona:     Teaching delivery style.

    Returns:
        A validated Lesson object.

    Raises:
        EnvironmentError: API key is missing.
        ConnectionError:  Network failure.
        ValueError:       AI returned invalid structure after retry.
        RuntimeError:     Rate limit or unexpected API error.
    """
    api_key = _get_api_key()
    prompt  = _build_prompt(topic, user_script, persona)

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type":  "application/json",
    }

    payload = {
        "model":    GROQ_MODEL,
        "messages": [
            {
                "role":    "system",
                "content": "You are an expert educator. You always respond with valid JSON only, no markdown, no code fences, no extra text whatsoever.",
            },
            {
                "role":    "user",
                "content": prompt,
            },
        ],
        "temperature": 0.65,
        "max_tokens":  4096,
    }

    last_error: Exception = RuntimeError("Lesson generation failed.")

    for attempt in range(3):  # Up to 3 attempts
        try:
            response = requests.post(
                GROQ_API_URL,
                headers=headers,
                json=payload,
                timeout=60,
            )
        except requests.exceptions.ConnectionError as e:
            raise ConnectionError(
                "Could not reach the Groq API. Check your internet connection."
            ) from e
        except requests.exceptions.Timeout:
            raise ConnectionError(
                "The Groq API request timed out. Try again in a moment."
            )

        # Rate limiting — brief wait then retry
        if response.status_code == 429:
            if attempt < 2:
                time.sleep(20)
                continue
            raise RuntimeError(
                "Rate limit reached. Please wait a moment and try again."
            )

        # Auth errors — stop immediately
        if response.status_code in (401, 403):
            raise EnvironmentError(
                "Groq API key is invalid or unauthorised. Check your GROQ_API_KEY in .env."
            )

        if not response.ok:
            last_error = RuntimeError(
                f"Groq API returned an unexpected error: "
                f"{response.status_code} — {response.text[:300]}"
            )
            if attempt < 2:
                time.sleep(5)
                continue
            raise last_error

        # Extract the text content
        try:
            data     = response.json()
            raw_text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            last_error = ValueError(
                "Groq returned an unexpected response format. "
                "This may be a temporary issue — please try again."
            )
            if attempt < 2:
                continue
            raise last_error from e

        # Validate the lesson structure
        try:
            return validate_lesson(raw_text)
        except ValueError as e:
            last_error = ValueError(f"The AI response failed validation: {e}")
            if attempt < 2:
                continue
            raise last_error

    raise last_error
