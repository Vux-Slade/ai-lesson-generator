# LearnAI Studio — Interactive AI Lesson Generator

A web application that turns any topic into a narrated, interactive AI-powered lesson — for students, teachers, and anyone who's curious.

> **Academic context:** Built as a mid-term project by Vuyo Mncina, supervised by Mr Hlatshwayo.

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        USER'S BROWSER                           │
│                                                                 │
│  ┌─────────────┐   ┌──────────────┐   ┌───────────────────┐    │
│  │  index.html │   │   app.js     │   │   avatar.js       │    │
│  │  (UI/Layout)│   │ (TTS, Quiz,  │   │ (SVG Avatar,      │    │
│  │             │──▶│  Save/Load,  │──▶│  Mouth Animation, │    │
│  │  style.css  │   │  Slides,     │   │  Blinking, Waves) │    │
│  │  (Design)   │   │  Captions)   │   │                   │    │
│  └─────────────┘   └──────┬───────┘   └───────────────────┘    │
│                            │  fetch POST /api/generate          │
│                    Web Speech API (built-in TTS)                │
└────────────────────────────┼────────────────────────────────────┘
                             │ HTTP (localhost:8080)
┌────────────────────────────▼────────────────────────────────────┐
│                    FASTAPI SERVER (Python)                       │
│                                                                 │
│  ┌──────────────┐   ┌─────────────┐   ┌────────────────────┐   │
│  │   main.py    │   │ lesson_gen  │   │   validator.py     │   │
│  │ (Routes,     │──▶│ .py         │   │ (Pydantic models,  │   │
│  │  Static      │   │ (Prompt     │──▶│  JSON validation,  │   │
│  │  Files,      │   │  Builder,   │   │  schema enforce)   │   │
│  │  CORS)       │   │  API calls, │   └────────────────────┘   │
│  └──────────────┘   │  Retry)     │                            │
│                      └──────┬──────┘   ┌────────────────────┐   │
│  ┌──────────────┐           │          │   storage.py       │   │
│  │  lessons/    │◀──────────┼──────────│ (save/load/delete  │   │
│  │  (JSON files)│           │          │  JSON lesson files) │   │
│  └──────────────┘           │          └────────────────────┘   │
│                              │ HTTPS                            │
└──────────────────────────────┼──────────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────────┐
│                    GROQ API (External)                           │
│         LLM: openai/gpt-oss-20b  │  Free tier, no expiry        │
│         Returns structured JSON lesson with sections,            │
│         narration, slide content, sources, quiz questions        │
└─────────────────────────────────────────────────────────────────┘
```

**What runs where:**
- **Browser** — UI rendering, Text-to-Speech, avatar animation, slide player, quiz, captions
- **FastAPI Server** — API routing, prompt engineering, JSON validation, file storage
- **Groq API** — LLM inference (lesson generation), accessed server-side only (key never in browser)

---

## What It Does

1. User enters a topic (and optionally pastes a script/outline)
2. The server calls the **Groq API (LLaMA/GPT-OSS)** to generate a structured lesson
3. The AI returns a validated lesson (≥4 sections: heading, narration, slide content, sources, quiz)
4. The app **speaks the lesson aloud** using the browser's Web Speech API
5. An **animated SVG avatar** reacts while speaking (mouth movement, blinking eyes)
6. Slides change per section with **live word-by-word captions**
7. Verified sources are listed with clickable links
8. Lessons can be **saved to disk** and reloaded without another API call

---

## Requirements

- Python 3.10 or later
- A **Groq API key** (free, permanent) — get one at [console.groq.com](https://console.groq.com)
- A modern browser (Chrome, Edge, Firefox, Safari)

---

## Setup and Running

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/ai-lesson-generator.git
cd ai-lesson-generator
```

### 2. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 3. Set your API key

Copy the example environment file and add your key:

```bash
# Windows (PowerShell)
Copy-Item .env.example .env
# Then open .env and replace the placeholder with your real key
```

```bash
# Mac / Linux
cp .env.example .env
# Then edit .env with your editor
```

Your `.env` file should look like this:

```
GROQ_API_KEY=gsk_your_real_key_here
```

> ⚠️ **Never commit your `.env` file. It is already in `.gitignore`.**

### 4. Start the server

```bash
python -m uvicorn backend.main:app --reload --port 8000
```

### 5. Open the app

Visit **[http://localhost:8000](http://localhost:8000)** in your browser.

---

## Running the Tests

All unit tests run without a live AI call (mocked data). Run from the project root:

```bash
python -m pytest backend/tests/ -v
```

Expected output: **50 tests passing**.

To also run the live Gemini API smoke-test (requires a valid key and internet):

```bash
python -m pytest test_gemini.py -v
```

---

## Project Structure

```
ai-lesson-generator/
├── backend/
│   ├── __init__.py          # Python package marker
│   ├── main.py              # FastAPI server and API routes
│   ├── lesson_gen.py        # Gemini API call and lesson generation
│   ├── validator.py         # Pydantic models — validates AI output (R11)
│   ├── storage.py           # Save/load/delete lessons to JSON files (R8)
│   └── tests/
│       ├── __init__.py
│       ├── test_validator.py  # 18 tests for validation logic
│       ├── test_storage.py    # 20 tests for save/load/delete system
│       └── test_api.py        # 12 integration tests for FastAPI routes
├── frontend/
│   ├── index.html           # Main HTML — semantic, accessible, SEO-ready
│   ├── style.css            # Premium dark mode design & responsive layouts
│   ├── app.js               # Frontend logic: TTS, player, quiz, save/load/delete
│   └── avatar.js            # Animated SVG avatar with sound visualizer (R6)
├── lessons/                 # Saved lesson JSON files (preloaded with sample lessons)
├── .env.example             # Template for the API key file
├── .gitignore               # Excludes .env and Python artefacts
├── requirements.txt         # Python dependencies
├── test_gemini.py           # Live Gemini API smoke test
└── README.md                # Project documentation
```

---

## API Endpoints

| Method   | Path                    | Description |
|----------|-------------------------|-------------|
| `POST`   | `/api/generate`         | Generate a new lesson from a topic & optional script |
| `POST`   | `/api/save`             | Save a lesson to disk |
| `GET`    | `/api/load/{filename}`  | Load a saved lesson |
| `GET`    | `/api/lessons`          | List all saved lessons |
| `DELETE` | `/api/lessons/{filename}` | Delete a saved lesson from disk |
| `GET`    | `/api/health`           | Server health and key status |
| `GET`    | `/docs`                 | Auto-generated interactive API docs |

---

## Libraries and Sources Used

| Library | Version | Purpose |
|---------|---------|---------|
| [FastAPI](https://fastapi.tiangolo.com/) | 0.115.5 | Web framework and API server |
| [Uvicorn](https://www.uvicorn.org/) | 0.32.1 | ASGI server to run FastAPI |
| [Pydantic](https://docs.pydantic.dev/) | 2.10.3 | Data validation for AI output (R11) |
| [python-dotenv](https://pypi.org/project/python-dotenv/) | 1.0.1 | Load API key from `.env` file |
| [Requests](https://docs.python-requests.org/) | 2.32.3 | HTTP calls to Gemini REST API |
| [pytest](https://pytest.org/) | 8.3.4 | Automated test framework |
| [httpx](https://www.python-httpx.org/) | 0.28.1 | Async HTTP client for tests |
| [Inter (Google Fonts)](https://fonts.google.com/specimen/Inter) | — | Body typography |
| [Outfit (Google Fonts)](https://fonts.google.com/specimen/Outfit) | — | Heading typography |

**APIs used:**
- [Google Gemini API](https://ai.google.dev/gemini-api/docs) — lesson generation and web search grounding

---

## Security

- The API key is stored in `.env` and loaded **server-side only**. It never appears in the browser code or in the repository.
- The `.env` file is listed in `.gitignore`.
- Path traversal is blocked in the load endpoint (filename is sanitised).

---

## Common Troubleshooting

| Problem | Solution |
|---------|----------|
| `GEMINI_API_KEY is not set` | Check your `.env` file exists and the key is correct |
| No sound in browser | Click the Play button — browsers block audio until a user gesture |
| AI response validation error | The model returned unexpected JSON; the app retries once automatically |
| Port 8000 already in use | Change `--port 8000` to `--port 8001` |
