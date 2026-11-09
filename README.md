# LearnAI Studio — Interactive AI Lesson Generator

A web application that turns any topic into a narrated, interactive AI-powered lesson — for students, teachers, and anyone who's curious.

> **Academic context:** Built as a mid-term project by Vuyo Mncina, supervised by Mr Hlatshwayo.

---

## System Architecture

```
Browser: static HTML/CSS/JS, presenter, Web Speech TTS, quiz and downloads
   │ POST /api/workflows; poll /api/workflows/{id}
   ▼
FastAPI routes ──► Workflow manager ──► Research
                         │              ├─ Zenserp Google results
                         │              ├─ bounded webpage text extraction
                         │              ├─ Wikipedia when Gemini is preferred
                         │              └─ Groq search fallback otherwise
                         ▼
                   Research analyst ─► Lesson designer
                                          │
                                          ├─ publish lesson to presenter
                                          ├─ local narration and quiz
                                          └─ background slide designer
                                                  │
                                                  ▼
                    Pydantic validation, PPTX export, local JSON archive
```

**What runs where:**
- **Browser** — UI, real workflow-stage progress, avatar animation, Text-to-Speech, interactive assessment, and downloads
- **FastAPI Server** — orchestration, role-specific provider selection, schema validation, PowerPoint export, and local JSON storage
- **Zenserp** — external search when `ZENSERP_API_KEY` is configured; retrieved public pages are fetched with size, timeout, redirect, and public-address limits
- **Gemini, Groq, Mistral, Cerebras** — configurable providers for research analysis, lesson writing, and optional slide design; keys remain server-side
- **Wikipedia** — direct public research fallback without an API key

---

## What It Does

1. The educator enters a topic, educational level, and optional learning objectives or syllabus.
2. Research retrieves search results and available page excerpts; the research analyst creates source-linked findings and flags uncertainty.
3. As soon as the lesson is validated, the presenter opens with section-based slides and narration. Those are immediately usable while one slide-design model call runs in the background. Lecturer notes reuse the lesson's slide content, and the quiz is produced with the lesson rather than in a separate call.
4. Pydantic validation checks each output and verifies that analyst findings only reference retrieved URLs. Failed downstream agents are reported, with clearly labeled fallbacks where available.
5. The frontend polls actual backend stage status; it does not simulate progress with timers. It opens the presenter as soon as the core lesson is ready and updates the player with designed slides when that background call finishes.
6. Completed packages are automatically saved to the local JSON archive and can be reloaded without another model call.
7. Slide output drives both the in-app lesson scenes and downloadable PowerPoint; the presentation output supplies avatar narration and lecturer notes.
8. Assessments include auto-graded multiple choice and self-reviewed short-answer/application items. Results are saved in the current browser's local storage.
9. Existing avatar, browser TTS, notes, archive, PowerPoint, narrated WebM, and optional silent MP4 features remain available.

### Download a narrated lesson video

In the lesson player, select **Record Narrated Video**. In the browser's sharing dialog choose **This tab** and enable **Share tab audio**. The app records the scene changes, browser voice, and existing illustrated-presenter animations locally, then exposes a `.webm` download. Use a current Chrome or Edge browser. This records the lesson player; it does not generate a photoreal avatar or use another video service.

### Automatic research and generation

Enter a topic and select **Generate Lesson**. The app searches with Zenserp when configured and fetches Wikipedia references. If Gemini is configured, it is preferred for every AI role unless a role-specific provider override is set, and the app uses Wikipedia rather than spending Groq quota on browser search. The blocking research analyst and lesson designer use Gemini 3.5 Flash-Lite; other Gemini roles use Gemini 3.8 Flash. Otherwise, Groq browser search is used when configured. Research analysis and lesson writing are separate model calls; the lesson includes its quiz, lecturer narration reuses its sections, and only designed slides require a separate background model call. The avatar remains available while those designed slides are prepared.

### Download slides

Select **Download Slides** in the lesson player to download a `.pptx` deck with designed slide titles, concise bullets, visual suggestions, and source references. It can be opened in PowerPoint, Google Slides, or LibreOffice. **Study Guide** downloads lesson notes, speaker notes, objectives, assessments, and references as Markdown.

---

## Requirements

- Python 3.10 or later
- At least one model API key: [Gemini](https://aistudio.google.com/apikey), [Groq](https://console.groq.com), [Mistral](https://console.mistral.ai/api-keys), or [Cerebras](https://cloud.cerebras.ai)
- A [Zenserp API key](https://app.zenserp.com/documentation) for independent search; without it, Groq browser search is used when configured, otherwise Wikipedia remains available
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

### 3. Optional: install FFmpeg for the legacy MP4 endpoint

The in-app narrated recording does not need FFmpeg. To use the separate legacy slide-only MP4 endpoint, install FFmpeg and make sure its `bin` folder is on your `PATH`. On Windows, add the
folder containing `ffmpeg.exe` to your user PATH, then close and reopen PowerShell or
VS Code. Verify it is available with:

```powershell
ffmpeg -version
```

The legacy MP4 endpoint requires FFmpeg and a system font. It creates a silent slide video; the in-app browser recording is the narrated video option.

### 4. Set your API key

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

Your `.env` file can look like this:

```
GROQ_API_KEY=gsk_your_real_key_here
GEMINI_API_KEY=your_gemini_key_here
ZENSERP_API_KEY=your_zenserp_key_here
MISTRAL_API_KEY=your_mistral_key_here
CEREBRAS_API_KEY=your_cerebras_key_here
```

Configure at least one model key. When `GEMINI_API_KEY` is present and role overrides are unset, all model-backed roles use Gemini (`gemini-3.8-flash`) exclusively; this temporary Gemini mode does not silently fall back to Groq or another provider. Optionally configure `RESEARCH_ANALYST_PROVIDER`, `LESSON_DESIGNER_PROVIDER`, `SLIDE_DESIGNER_PROVIDER`, `PRESENTATION_WRITER_PROVIDER`, or `ASSESSMENT_WRITER_PROVIDER` to override a role. Role settings accept `gemini`, `groq`, `mistral`, or `cerebras`; explicitly routed roles can fall back only to providers with configured keys. Without Zenserp, Gemini mode uses Wikipedia rather than making Groq browser-search calls. Provider quotas still apply.

> ⚠️ **Never commit your `.env` file. It is already in `.gitignore`.**

### 5. Start the server

```bash
python -m uvicorn backend.main:app --reload --port 8000
```

### 6. Open the app

Visit **[http://localhost:8000](http://localhost:8000)** in your browser.

---

## Running the Tests

All unit tests run without a live AI call (mocked data). Run from the project root:

```bash
python -m pytest backend/tests/ -v
```

Expected output: all backend tests passing.

---

## Project Structure

```
ai-lesson-generator/
├── backend/
│   ├── __init__.py          # Python package marker
│   ├── main.py              # FastAPI server and API routes
│   ├── orchestration.py     # Workflow coordinator, stage status and package archive
│   ├── agents.py            # Research analyst and content-generation roles
│   ├── providers.py         # Role-based model provider routing
│   ├── research.py          # Zenserp, webpage extraction and fallbacks
│   ├── lesson_gen.py        # Legacy generation and shared prompt/API helpers
│   ├── slides_export.py     # PowerPoint slide deck generation
│   ├── validator.py         # Pydantic models — validates AI output (R11)
│   ├── storage.py           # Save/load/delete lessons to JSON files (R8)
│   └── tests/
│       ├── __init__.py
│       ├── test_validator.py  # Validation tests
│       ├── test_storage.py    # Save/load/delete tests
│       ├── test_api.py        # FastAPI route integration tests
│       ├── test_lesson_gen.py # Research and provider fallback tests
│       └── test_multi_agent_workflow.py # Agent and workflow tests
├── frontend/
│   ├── index.html           # Main HTML — semantic, accessible, SEO-ready
│   ├── style.css            # Premium dark mode design & responsive layouts
│   ├── app.js               # Frontend logic: TTS, player, quiz, save/load/delete
│   └── avatar.js            # Animated SVG avatar with sound visualizer (R6)
├── lessons/                 # Saved lesson JSON files (preloaded with sample lessons)
├── .env.example             # Template for the API key file
├── .gitignore               # Excludes .env and Python artefacts
├── requirements.txt         # Python dependencies
└── README.md                # Project documentation
```

---

## API Endpoints

| Method   | Path                    | Description |
|----------|-------------------------|-------------|
| `POST`   | `/api/workflows`        | Start a full educational package workflow |
| `GET`    | `/api/workflows/{id}`   | Read actual stage progress and completed package |
| `POST`   | `/api/generate`         | Legacy synchronous lesson generation |
| `POST`   | `/api/save`             | Save a lesson to disk |
| `GET`    | `/api/load/{filename}`  | Load a saved lesson |
| `GET`    | `/api/lessons`          | List all saved lessons |
| `DELETE` | `/api/lessons/{filename}` | Delete a saved lesson from disk |
| `GET`    | `/api/health`           | Server health and key status |
| `POST`   | `/api/slides/pptx`      | Download lesson slides as a PowerPoint deck |
| `POST`   | `/api/video/render`     | Render a lesson as an MP4 slide video |
| `GET`    | `/api/video/{filename}` | Preview or download a generated MP4 |
| `GET`    | `/docs`                 | Auto-generated interactive API docs |

---

## Libraries and Sources Used

| Library | Version | Purpose |
|---------|---------|---------|
| [FastAPI](https://fastapi.tiangolo.com/) | 0.115.5 | Web framework and API server |
| [Uvicorn](https://www.uvicorn.org/) | 0.32.1 | ASGI server to run FastAPI |
| [Pydantic](https://docs.pydantic.dev/) | 2.10.3 | Data validation for AI output (R11) |
| [python-dotenv](https://pypi.org/project/python-dotenv/) | 1.0.1 | Load API key from `.env` file |
| [Requests](https://docs.python-requests.org/) | 2.32.3 | HTTP calls to providers, Zenserp, and Wikipedia |
| [python-pptx](https://python-pptx.readthedocs.io/) | 1.0.2 | Generate downloadable PowerPoint slides |
| [pytest](https://pytest.org/) | 8.3.4 | Automated test framework |
| [httpx](https://www.python-httpx.org/) | 0.28.1 | Async HTTP client for tests |
| [Inter (Google Fonts)](https://fonts.google.com/specimen/Inter) | — | Body typography |
| [Outfit (Google Fonts)](https://fonts.google.com/specimen/Outfit) | — | Heading typography |

**API used:**
- [Zenserp API](https://app.zenserp.com/documentation) — Google search results
- [Groq API](https://console.groq.com/docs) — configurable analysis/provider and browser-search fallback
- [Mistral API](https://docs.mistral.ai/api/) — configurable lesson/presentation provider
- [Cerebras API](https://inference-docs.cerebras.ai/api-reference/chat-completions) — configurable slide/assessment provider
- [Wikipedia API](https://www.mediawiki.org/wiki/API:Search) — reference lookup without an API key

---

## Security

- The API key is stored in `.env` and loaded **server-side only**. It never appears in the browser code or in the repository.
- The `.env` file is listed in `.gitignore`.
- Path traversal is blocked in the load endpoint (filename is sanitised).

---

## Common Troubleshooting

| Problem | Solution |
|---------|----------|
| `GROQ_API_KEY is not set` | Check your `.env` file exists and contains a valid Groq key |
| Groq rate limit during search | Add a Mistral or Cerebras key; the lesson can then continue using Wikipedia sources |
| No sound in browser | Click the Play button — browsers block audio until a user gesture |
| AI response validation error | The model returned unexpected JSON; the app retries once automatically |
| Port 8000 already in use | Change `--port 8000` to `--port 8001` |
