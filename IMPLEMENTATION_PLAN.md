# Implementation Plan

## Phase 1: Stabilise the backend
- Harden validation for quiz and lesson data.
- Ensure persona style is included in generation prompts.
- Keep API errors explicit and user-friendly.

## Phase 2: Add a reliable media workflow
- Provide a lightweight FFmpeg-based video renderer for lesson slides.
- Expose render and serve routes for MP4 preview output.
- Keep the fallback usable even when model-based avatar generation is unavailable.

## Phase 3: Improve product polish
- Add download/export controls in the frontend.
- Keep saved lessons and study notes intact.
- Improve onboarding, loading states, and error messages.

## Phase 4: Demo and verification
- Validate backend tests.
- Run a local smoke test for the render endpoint when FFmpeg is available.
- Confirm generated files are playable and downloadable from the app.
