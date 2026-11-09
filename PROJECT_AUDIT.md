# Project Audit

## Existing architecture
- Frontend: static HTML/CSS/JS served by FastAPI from the `frontend/` directory.
- Backend: FastAPI application in `backend/main.py` exposing generation, save, load, and lesson endpoints.
- AI layer: `backend/lesson_gen.py` calls the Groq chat-completions API and validates the returned JSON with `backend/validator.py`.
- Storage: `backend/storage.py` writes lesson JSON files into the `lessons/` directory.
- UI features: topic generation, persona selection, local notes, saved lessons, TTS playback, quiz modal, and a study-guide export.

## Implemented features
- Topic-based lesson generation with optional user outline.
- Structured lesson validation with sections, sources, and quiz data.
- Save/load/delete lesson archive from disk.
- TTS playback and section navigation in the browser.
- Theme control, notes capture, quiz interactions, and saved lesson modal.

## Missing requirements
- A provider-backed photoreal AI video pipeline with narration audio, lip sync, captions, and scene synchronization.
- More robust persona integration in the backend prompt-building flow.
- Production-grade fallback handling for missing FFmpeg or malformed generated media.

## Broken or incomplete functionality
- Persona selection existed in the UI but the backend prompt builder was ignoring it.
- The project now exports a playable silent slide-only MP4 fallback. It does not include avatar footage or narration audio, so it is not yet a Synthesia-style video product.
- Some defaults in the validation model were unsafe for reuse (mutable default list).

## Technical risks
- Heavy AI generation can fail or be rate-limited; the API should be retried with clear error feedback.
- Video rendering depends on FFmpeg being installed on the runtime host.
- LLM output can be malformed or contain markdown code fences; robust validation remains essential.

## Recommended implementation order
1. Fix the backend persona flow and validation edge cases.
2. Select an avatar-video provider or user-owned presenter footage; keep credentials server-side.
3. Generate scene audio and presenter clips, then compose synchronized scenes and captions into MP4.
4. Preserve the silent local slide export as a no-provider fallback.
5. Finish studio polish, accessibility, and provider-independent integration tests.
