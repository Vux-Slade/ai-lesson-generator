"""
test_gemini.py — Quick smoke-test for the Gemini API connection.

This file tests ONLY that:
  1. The GEMINI_API_KEY is present in the environment.
  2. The API is reachable (requires internet + a valid key at runtime).

Unlike the unit tests in backend/tests/, this test makes a REAL API call.
Skip it in CI or offline environments:

    pytest test_gemini.py -v           # Run it (needs a live key)
    pytest backend/tests/ -v           # Unit tests — no API call needed

WHY a separate file:
  - Keeps live-API tests separate from offline unit tests.
  - The marker can run the unit tests without a key to check logic.
  - The supervisor can run this file to see the real API working.
"""

import json
import os

import pytest
import requests
from dotenv import load_dotenv

load_dotenv()

# ─── Skip the whole module if no key is configured ────────────────────────────

API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
pytestmark = pytest.mark.skipif(
    not API_KEY,
    reason="GEMINI_API_KEY not set — skipping live API smoke-test"
)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_MODEL    = "gemini-1.5-flash"


# ─── Tests ────────────────────────────────────────────────────────────────────

class TestGeminiConnection:
    """Live smoke-tests that verify the Gemini API key and endpoint work."""

    def test_api_key_is_set(self):
        """GEMINI_API_KEY must be non-empty."""
        assert API_KEY, "GEMINI_API_KEY is empty"

    def test_api_key_looks_valid(self):
        """Key should be a reasonable length (basic sanity check)."""
        assert len(API_KEY) > 10, "API key looks too short to be valid"

    def test_gemini_health_ping(self):
        """
        Send a tiny prompt to the Gemini API and check we get a 200 response.
        This verifies: key is valid, endpoint is reachable, quota not exhausted.
        """
        url = f"{GEMINI_API_BASE}/{GEMINI_MODEL}:generateContent?key={API_KEY}"
        payload = {
            "contents": [{"parts": [{"text": "Reply with exactly one word: hello"}]}],
            "generationConfig": {"maxOutputTokens": 10, "temperature": 0}
        }
        try:
            resp = requests.post(url, json=payload, timeout=30)
        except requests.exceptions.ConnectionError:
            pytest.skip("No internet connection — skipping live API test")
        except requests.exceptions.Timeout:
            pytest.skip("Gemini API request timed out — skipping")

        assert resp.status_code == 200, (
            f"Gemini API returned {resp.status_code}: {resp.text[:200]}"
        )

    def test_gemini_returns_text_content(self):
        """
        Verify that the Gemini API response contains parseable text.
        """
        url = f"{GEMINI_API_BASE}/{GEMINI_MODEL}:generateContent?key={API_KEY}"
        payload = {
            "contents": [{"parts": [{"text": "What is 2 + 2? Answer with only the number."}]}],
            "generationConfig": {"maxOutputTokens": 10, "temperature": 0}
        }
        try:
            resp = requests.post(url, json=payload, timeout=30)
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
            pytest.skip("Network unavailable — skipping live API test")

        if resp.status_code != 200:
            pytest.skip(f"API returned {resp.status_code} — quota or key issue, skipping")

        data = resp.json()
        # Navigate the response structure
        assert "candidates" in data, "Response missing 'candidates' key"
        candidates = data["candidates"]
        assert len(candidates) > 0, "No candidates returned"
        text = candidates[0]["content"]["parts"][0]["text"]
        assert "4" in text, f"Expected '4' in response, got: {text!r}"

