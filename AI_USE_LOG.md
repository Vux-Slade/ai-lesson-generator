# AI Use Log — LearnAI Studio
**Student:** Vuyo Mncina | **Project:** AI Lesson Generator Mid-Term

Gemini was used in an earlier development experiment and is now available as a
configured model provider for lesson generation and workflow agents.

This log records every significant use of AI assistance during development, as required by the project brief.

---

## What AI Was Used For

### 1. Backend Architecture & FastAPI Setup
**What I asked:** How to structure a FastAPI server with static file serving, Pydantic validation, and file-based storage.
**What I used:** The overall folder structure (backend/frontend split), the route naming pattern, and Pydantic model design.
**What I changed/rejected:** Rejected the suggested use of a database (SQLite) — replaced with simple JSON file storage since offline lesson loading doesn't need a full DB.

---

### 2. Prompt Engineering for Structured JSON Output
**What I asked:** How to get an LLM to reliably return a specific JSON schema with narration, slides, quiz, and sources.
**What I used:** The base prompt template structure.
**What I changed/rejected:** The initial prompt didn't enforce "spoken English" narration — added explicit instructions banning raw URLs, symbols, and markdown inside narration text after testing showed the AI kept including them.

---

### 3. SVG Avatar Animation
**What I asked:** How to animate an SVG mouth with phoneme shapes during speech synthesis.
**What I used:** The three mouth shape SVG paths (open-1, open-2, open-3) and the interval-based switching logic.
**What I changed/rejected:** Rejected a CSS keyframe approach (too rigid) — kept the JavaScript interval system so it can be paused, stopped, and restarted when the avatar character is switched.

---

### 4. Web Speech API Integration
**What I asked:** How to use `SpeechSynthesisUtterance` with `onboundary` events for live word captions.
**What I used:** The `onboundary` handler pattern and `charIndex + charLength` substring approach.
**What I changed/rejected:** Added `onerror` handling and the `e.error !== 'interrupted'` guard after discovering that stopping speech mid-sentence fires an error event that should not show in the UI.

---

### 5. Validator Robustness
**What I asked:** How to strip markdown code fences from AI responses before JSON parsing.
**What I used:** The regex pattern for ` ```json ... ``` ` blocks.
**What I changed/rejected:** Extended it to also strip `<think>...</think>` reasoning blocks (needed after switching to Qwen model) and added a fallback that extracts the first `{...}` object from malformed responses.

---

## Cases Where the AI Was Wrong

### Case 1 — Model Name Hallucination
**What happened:** The AI (via Gemini API) was initially called with model name `gemini-3.5-flash-lite` which does not exist. The API returned a 404.
**How I handled it:** Checked the official Gemini model list at `ai.google.dev`, updated to a valid model name. Added explicit model validation in the error handling so future model-not-found errors show a clear message rather than a raw 404.

### Case 2 — Qwen Model Returning `<think>` Tags
**What happened:** After switching to `qwen/qwen3.8-27b` on Groq, the model prepended multi-paragraph chain-of-thought reasoning blocks wrapped in `<think>...</think>` tags before the JSON output. The JSON validator failed with "invalid JSON" because the raw string didn't start with `{`.
**How I handled it:** Updated `_strip_code_fence()` in `validator.py` to strip `<think>.*</think>` using a regex before attempting JSON parsing. Also added a fallback that finds the first `{` and last `}` to extract valid JSON even if there is surrounding text.

### Case 3 — Sources with Made-Up URLs
**What happened:** In early testing, the AI generated lesson sources with plausible-looking but entirely fabricated URLs (e.g., `https://journals.nature.com/article/nonexistent-doi`).
**How I handled it:** Added a note in the prompt requiring sources from real, common domains. Also added a disclaimer comment in the frontend sources panel informing users to verify links.

---

## Libraries and Tools Cited

| Library | Purpose | Link |
|---|---|---|
| FastAPI | Backend web framework | https://fastapi.tiangolo.com |
| Uvicorn | ASGI server | https://www.uvicorn.org |
| Pydantic v2 | Data validation | https://docs.pydantic.dev |
| python-dotenv | Load `.env` API keys | https://pypi.org/project/python-dotenv |
| Requests | HTTP calls to Groq, Mistral, Cerebras, and Wikipedia APIs | https://docs.python-requests.org |
| pytest | Automated testing | https://pytest.org |
| httpx | Async HTTP client for tests | https://www.python-httpx.org |
| Web Speech API | Browser TTS + captions | https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API |
| Gemini API | Model-backed lesson and workflow agents | https://ai.google.dev/gemini-api/docs/openai |
| Groq API | Model-backed agents and optional automatic web search | https://console.groq.com/docs |
| Mistral API | Structured lesson authoring | https://docs.mistral.ai/api |
| Cerebras API | Lesson-authoring fallback | https://inference-docs.cerebras.ai/api-reference/chat-completions |
| Wikipedia API | Agent-team reference lookup | https://www.mediawiki.org/wiki/API:Search |
| Plus Jakarta Sans | Body font | https://fonts.google.com/specimen/Plus+Jakarta+Sans |
| Newsreader | Serif heading font | https://fonts.google.com/specimen/Newsreader |
| JetBrains Mono | Code/mono font | https://fonts.google.com/specimen/JetBrains+Mono |
