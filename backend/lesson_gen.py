"""
lesson_gen.py — Calls the Gemini API to generate a structured lesson.

WHY: This is the heart of the app. It takes a topic (and optional script),
builds a carefully engineered prompt, calls Gemini with Google Search grounding
(for live web data — R3), and returns a validated Lesson object.

Key design decisions:
- We use Gemini's "google_search" tool (grounding) instead of a separate search API.
  This means one key, one service, less complexity — and it's free tier compatible.
- The prompt explicitly asks for JSON in our exact schema so the validator can pass it.
- We retry ONCE if the first response fails validation (handles transient weirdness).
- All errors are caught and re-raised with clear messages (R10).
- The API key is loaded from environment variables ONLY — never hardcoded (R9).
"""

from __future__ import annotations

import json
import os
import re
from typing import Optional

import requests
from dotenv import load_dotenv

from .validator import Lesson, validate_lesson

# Load the .env file at import time
load_dotenv()

# Gemini API endpoint — using the REST API (no extra SDK needed, easy to explain)
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_MODEL = "gemini-3.5-flash-lite"  # Fast, highly capable, free-tier supported


def _get_api_key() -> str:
    """Read the API key from the environment. Raise a clear error if missing."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise EnvironmentError(
            "GEMINI_API_KEY is not set. "
            "Add it to your .env file and restart the server."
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
    """
    Build the prompt that tells the AI exactly what JSON structure to return.
    """
    persona_instruction = PERSONA_STYLES.get(persona or "ted_talk", PERSONA_STYLES["ted_talk"])

    script_instruction = ""
    if user_script and user_script.strip():
        script_instruction = f"""
The user has provided a script or outline. Use it as the backbone of the lesson.
Keep its key points and structure, but check the facts and enrich it with current
information from your search results. Do not deviate from its main message.

USER SCRIPT:
{user_script.strip()}
"""

    return f"""You are an award-winning educator delivering a world-class lesson.

Topic: {topic}
{script_instruction}

STYLE & DELIVERY GUIDELINES:
{persona_instruction}

Use your Google Search tool to find CURRENT and ACCURATE information about this topic.

Return ONLY valid JSON — no markdown fences, no extra text — matching this exact schema:

{{
  "title": "A punchy, engaging lesson title",
  "topic": "{topic}",
  "sections": [
    {{
      "heading": "Engaging section heading",
      "narration": "Text to be spoken aloud by the avatar. Write for the ear: spoken English, conversational rhythm, short punchy sentences. Avoid dry listing, raw URLs, asterisks, brackets, or symbols that sound strange when spoken aloud.",
      "slide_content": "Bullet points, key takeaway, or code snippet displayed cleanly on the slide."
    }}
  ],
  "sources": [
    {{
      "title": "Name of the source",
      "url": "https://full-url.com"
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
- Each section narration: 3–6 sentences, engaging tone, spoken English only
- At least 3 sources with real URLs from your search results
- All facts must come from or be verified by your search results
- No section narration should contain raw URLs, markdown, or symbols that sound odd aloud
- 3 to 4 multiple-choice quiz questions directly testing concepts taught in the lesson

Return ONLY the JSON object. Nothing else."""


def generate_lesson(topic: str, user_script: Optional[str] = None, persona: Optional[str] = "ted_talk") -> Lesson:
    """
    Generate a lesson on the given topic using the Gemini API.

    Args:
        topic:       The topic the user entered.
        user_script: Optional script/outline pasted by the user (R1).
        persona:     Teaching delivery style (ted_talk, eli5, tech_lead, exam_master).

    Returns:
        A validated Lesson object.

    Raises:
        EnvironmentError: API key is missing (R10).
        ConnectionError:  Network failure (R10).
        ValueError:       AI returned invalid structure, even after retry (R10).
        RuntimeError:     Rate limit or unexpected API error (R10).
    """
    api_key = _get_api_key()
    prompt = _build_prompt(topic, user_script, persona)

    url = f"{GEMINI_API_BASE}/{GEMINI_MODEL}:generateContent?key={api_key}"

    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ],
        "tools": [
            {"google_search": {}}  # Enables live web search grounding (R3)
        ],
        "generationConfig": {
            "temperature": 0.4,        # Lower = more factual, less creative
            "maxOutputTokens": 4096,   # Cap to control cost (security rule)
            "responseMimeType": "text/plain"
        }
    }

    # Make the API call — retry once on validation failure
    for attempt in range(2):
        try:
            response = requests.post(
                url,
                json=payload,
                timeout=60  # 60 second timeout — lessons can take a moment
            )
        except requests.exceptions.ConnectionError as e:
            raise ConnectionError(
                "Could not reach the Gemini API. Check your internet connection."
            ) from e
        except requests.exceptions.Timeout:
            raise ConnectionError(
                "The Gemini API request timed out. Try again in a moment."
            )

        # If search tool quota is exhausted (429 on free tier), retry immediately without tools
        if response.status_code == 429 and "tools" in payload:
            payload_no_tools = dict(payload)
            payload_no_tools.pop("tools", None)
            payload = payload_no_tools
            try:
                response = requests.post(url, json=payload, timeout=60)
            except requests.exceptions.RequestException:
                pass

        # Handle HTTP errors (R10: rate limit, auth, etc.)
        if response.status_code == 429:
            raise RuntimeError(
                "Gemini API rate limit reached. Wait a minute and try again."
            )
        if response.status_code == 401 or response.status_code == 403:
            raise EnvironmentError(
                "Gemini API key is invalid or unauthorised. Check your GEMINI_API_KEY."
            )
        if not response.ok:
            if "tools" in payload:
                payload.pop("tools", None)
                continue
            raise RuntimeError(
                f"Gemini API returned an unexpected error: "
                f"{response.status_code} — {response.text[:300]}"
            )

        # Extract the text content from the response
        try:
            data = response.json()
            raw_text = (
                data["candidates"][0]["content"]["parts"][0]["text"]
            )
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            if attempt == 0:
                continue  # Try once more before giving up
            raise ValueError(
                "Gemini returned an unexpected response format. "
                "This may be a temporary issue — please try again."
            ) from e

        # Validate the lesson structure (R11)
        try:
            return validate_lesson(raw_text)
        except ValueError as e:
            if attempt == 0:
                # Retry once with the same prompt — transient weirdness happens
                continue
            raise ValueError(
                f"The AI response failed validation after two attempts: {e}"
            ) from e

    # Should never reach here, but just in case
    raise RuntimeError("Lesson generation failed after retrying.")
