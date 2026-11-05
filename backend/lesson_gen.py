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


def _build_prompt(topic: str, user_script: Optional[str], persona: Optional[str] = None) -> str:
    """
    Build the prompt that tells the AI to generate a comprehensive, high-depth university lesson.
    Combines intuitive real-world analogies, deep theoretical mechanisms, concrete examples,
    and high-yield exam takeaways.
    """
    script_instruction = ""
    if user_script and user_script.strip():
        # Truncate outline/syllabus to first 3500 characters to stay safely within model token limits
        safe_script = user_script.strip()[:3500]
        script_instruction = f"""
CUSTOM SYLLABUS / USER OUTLINE PROVIDED:
The user has provided an outline or syllabus script below. Use it as the strict backbone of the lesson.
Follow its progression, preserve its key concepts, and expand each point with rigorous explanation.

USER SCRIPT / SYLLABUS:
{safe_script}
"""

    return f"""You are a distinguished university professor delivering an in-depth, rigorous masterclass.
The goal is for the student to truly master this topic, understand the underlying mechanisms,
and be able to take detailed, actionable notes.

TOPIC: {topic}
{script_instruction}

PEDAGOGICAL STRUCTURE REQUIREMENTS:
1. DEPTH & SUBSTANCE: Do NOT give high-level summaries. Explain the "why" and "how" behind every concept.
2. NARRATION:
   - Provide 5 comprehensive sections.
   - Each section narration MUST be 6 to 9 substantive, engaging spoken sentences.
   - Write for the ear: spoken English, clear pacing, punchy cadence. No raw URLs, asterisks, or markdown symbols inside narration.
3. SLIDE CONTENT:
   - Provide structured, high-value bullet points and takeaways that students can copy into their notes.
   - Include key definitions, mechanisms, or principles.
4. SECTION BLUEPRINT:
   - Section 1: Foundations & The Core Problem (hook, context, fundamental definition)
   - Section 2: Core Mechanism & Theoretical Architecture (how it actually works step-by-step)
   - Section 3: Deep Technical Breakdown (trade-offs, key equations/algorithms/systems)
   - Section 4: Real-World Case Study & Application (how industry or nature uses it in practice)
   - Section 5: Common Misconceptions, Pitfalls & Key Exam Takeaways
5. SOURCES & QUIZ:
   - At least 3 verified, realistic source references with URLs.
   - 4 challenging multiple-choice questions testing deep comprehension.

Return ONLY valid JSON — no markdown fences, no extra text — matching this exact schema:

{{
  "title": "A definitive, academic masterclass title",
  "topic": "{topic}",
  "sections": [
    {{
      "heading": "Clear, informative section heading",
      "narration": "6 to 9 detailed spoken sentences explaining the concept thoroughly. Engaging, conversational rhythm, clear flow, no symbols.",
      "slide_content": "• Key Principle 1: Detailed explanation\n• Mechanism / Rule: Exact formula or rule\n• Core Takeaway: High-yield note for revision"
    }}
  ],
  "sources": [
    {{
      "title": "Academic or authoritative source name",
      "url": "https://a-real-relevant-url.org"
    }}
  ],
  "quiz": [
    {{
      "question": "A rigorous question testing mechanism comprehension",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "correct_index": 0,
      "explanation": "Thorough breakdown of why this option is correct and why the others fail"
    }}
  ]
}}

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
        "temperature": 0.5,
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
