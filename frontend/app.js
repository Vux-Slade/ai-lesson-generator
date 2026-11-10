/**
 * app.js — Frontend application logic for the AI Lesson Generator.
 *
 * Responsibilities:
 *   1. Sending the generate request to the backend (POST /api/generate)
 *   2. Running the lesson player: TTS (Web Speech API), slides, progress
 *   3. Voice and speed controls (R5)
 *   4. Section navigation: play/pause, next, previous (R5)
 *   5. Live captions/transcript on the slide (R7)
 *   6. Save and load lessons (R8)
 *   7. Error handling with user-friendly messages (R10)
 *
 * WHY Web Speech API:
 *   - Built into every modern browser — no API key, no cost, no external service.
 *   - Supports voice selection and speed control natively.
 *   - Works offline once the page is loaded.
 *
 * WHY no framework:
 *   - Vanilla JS is fully explainable line by line in the viva.
 *   - No build step = the lecturer can open the app with one command.
 */

'use strict';

// ── State ──────────────────────────────────────────────────────────────────────
let currentLesson   = null;   // The validated lesson object from the backend
let currentLessonSavedFilename = null;
let activeWorkflowId = null;
let workflowStartedAt = 0;
let workflowStageStartedAt = 0;
let workflowProgressStage = '';
let currentSection  = 0;      // Index of the section being shown/played
let isPlaying       = false;  // Is TTS currently running?
let isSpeechPaused  = false;  // Has user temporarily paused speech?
let pausedCharIndex = 0;      // Character offset where speech was paused
let currentNarrationText = ''; // Full narration of current section
let currentNarrationOffset = 0; // Starting offset for current utterance
let lastSpokenCharIndex = 0;   // Last word charIndex reported by onboundary
let utterance       = null;   // Current SpeechSynthesisUtterance
let voices          = [];     // Available TTS voices
let selectedVoice   = null;   // Currently chosen SpeechSynthesisVoice
let speechRate      = 1.0;    // Playback speed multiplier
let selectedPersona = 'ted_talk'; // Teaching delivery style
let pendingLesson = null;
let pendingLessonFilename = null;
let presenterChooserForPlayer = false;
let selectedPresenterKey = 'nova';
let orderedVoices = [];
let videoRecordingCompletion = null;
let recordedVideoUrl = null;

const PRESENTER_VOICE_PROFILES = {
  nova: { preferredNames: ['george', 'david', 'guy', 'mark', 'james'] },
  maya: { preferredNames: ['hazel', 'susan', 'zira', 'aria', 'jenny', 'samantha'] },
  axel: { preferredNames: ['david', 'guy', 'mark', 'james', 'george'] },
};

const PRESENTER_OPTIONS = [
  { key: 'nova', name: 'Prof. Vance', specialty: 'Technology & AI', badge: 'Technology' },
  { key: 'maya', name: 'Dr. Maya', specialty: 'Life sciences', badge: 'Biology' },
  { key: 'axel', name: 'Dean Axel', specialty: 'Systems engineering', badge: 'Engineering' },
];

// ── Theme Management (Friendly Light / Dark Toggle) ───────────────────────────
function initTheme() {
  const saved = localStorage.getItem('learnai_theme') || 'light';
  document.documentElement.setAttribute('data-theme', saved);
  updateThemeIcon(saved);
}

function toggleTheme() {
  const current = document.documentElement.getAttribute('data-theme') || 'light';
  const next = current === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem('learnai_theme', next);
  updateThemeIcon(next);
  showToast(next === 'dark' ? '🌙 Dark theme enabled' : '☀️ Light theme enabled', 'info');
}

function updateThemeIcon(theme) {
  const btn = $('btn-theme-toggle');
  if (btn) {
    btn.innerHTML = theme === 'dark'
      ? '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="5"/><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/></svg>'
      : '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';
  }
}

// ── Quick Topic Fill ────────────────────────────────────────────────────────
function setQuickTopic(topic) {
  const input = $('topic-input');
  if (input) {
    input.value = topic;
    input.focus();
  }
}

// ── Persona Selection ─────────────────────────────────────────────────────────
function selectPersona(personaKey) {
  selectedPersona = personaKey;
  document.querySelectorAll('.persona-chip').forEach(chip => {
    chip.classList.toggle('active', chip.dataset.persona === personaKey);
  });
}

// ── DOM Shortcuts ──────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);

// ── Voices — load available voices (async in some browsers) ───────────────────
function loadVoices() {
  voices = window.speechSynthesis.getVoices();
  const sel = $('voice-select');
  const englishVoices = voices.filter(v => v.lang.startsWith('en'));
  orderedVoices = [...englishVoices, ...voices.filter(v => !v.lang.startsWith('en'))];

  if (sel) {
    sel.replaceChildren();
    if (orderedVoices.length === 0) {
      sel.add(new Option('Browser default voice', ''));
    } else {
      orderedVoices.forEach((voice, index) => {
        sel.add(new Option(`${voice.name} (${voice.lang})`, String(index)));
      });
    }
  }

  applyPresenterVoice(false);
}

// SpeechSynthesis voices load asynchronously in Chrome
if (typeof speechSynthesis !== 'undefined') {
  speechSynthesis.onvoiceschanged = loadVoices;
  loadVoices();
}

// ── Keyboard Shortcuts ─────────────────────────────────────────────────────────
document.addEventListener('keydown', (e) => {
  // Only active when the lesson player is visible
  if (!currentLesson) return;
  // Don't intercept when user is typing in an input/textarea
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;

  switch (e.key) {
    case ' ':            // Space = play / pause
      e.preventDefault();
      togglePlayPause();
      break;
    case 'ArrowRight':   // → = next section
      e.preventDefault();
      nextSection();
      break;
    case 'ArrowLeft':    // ← = previous section
      e.preventDefault();
      prevSection();
      break;
    case 'Escape':       // Esc = stop and go home
      stopSpeech();
      break;
  }
});

function onVoiceChange() {
  const sel = $('voice-select');
  const idx = Number.parseInt(sel.value, 10);
  selectedVoice = orderedVoices[idx] || null;
  if (selectedVoice) {
    const savedVoices = JSON.parse(localStorage.getItem('learnai_presenter_voices') || '{}');
    savedVoices[selectedPresenterKey] = selectedVoice.voiceURI;
    localStorage.setItem('learnai_presenter_voices', JSON.stringify(savedVoices));
  }
  if (isPlaying) {
    // Restart the current section with the new voice
    stopSpeech();
    speakSection(currentSection);
  }
}

function applyPresenterVoice(restartSpeech = true) {
  const profile = PRESENTER_VOICE_PROFILES[selectedPresenterKey];
  if (!profile || orderedVoices.length === 0) {
    selectedVoice = null;
    return;
  }

  const savedVoices = JSON.parse(localStorage.getItem('learnai_presenter_voices') || '{}');
  const savedVoice = orderedVoices.find(voice => voice.voiceURI === savedVoices[selectedPresenterKey]);
  const preferredVoice = profile.preferredNames
    .map(name => orderedVoices.find(voice => voice.lang.startsWith('en') && voice.name.toLowerCase().includes(name)))
    .find(Boolean);
  selectedVoice = savedVoice || preferredVoice || orderedVoices.find(voice => voice.lang.startsWith('en')) || null;

  const sel = $('voice-select');
  if (sel) {
    sel.value = String(orderedVoices.indexOf(selectedVoice));
  }
  if (restartSpeech && isPlaying) {
    stopSpeech();
    speakSection(currentSection);
  }
}

function onSpeedChange(val) {
  speechRate = parseFloat(val);
  $('speed-label').textContent = `${speechRate.toFixed(1)}×`;
  if (isPlaying) {
    stopSpeech();
    speakSection(currentSection);
  }
}

// ── UI helpers ─────────────────────────────────────────────────────────────────
function showError(msg) {
  $('error-banner').classList.remove('hidden');
  $('error-message').textContent = msg;
}

function hideError() {
  $('error-banner').classList.add('hidden');
}

function showToast(msg, type = 'success') {
  const toast = $('toast');
  toast.textContent = msg;
  toast.className   = `toast ${type}`;
  toast.classList.remove('hidden');
  setTimeout(() => toast.classList.add('hidden'), type === 'error' ? 10000 : 3000);
}

const WORKFLOW_STAGE_LABELS = {
  research: 'Researching sources and webpages...',
  analysis: 'Analysing evidence and objectives...',
  lesson: 'Designing the lesson...',
  slides: 'Creating distributable slides...',
  presentation: 'Preparing lecturer narration...',
  assessment: 'Building aligned assessments...',
  completed: 'Your educational package is ready.',
  failed: 'The workflow could not be completed.',
  queued: 'Starting the lesson workflow...',
};

function renderWorkflowProgress(workflow) {
  const stage = workflow.current_stage || 'queued';
  if (stage !== workflowProgressStage) {
    workflowProgressStage = stage;
    workflowStageStartedAt = Date.now();
  }
  const coreStages = ['research', 'analysis', 'lesson'];
  const stageIndex = coreStages.indexOf(stage);
  const phase = stageIndex >= 0 ? stageIndex + 1 : stage === 'queued' ? 1 : 3;
  const phaseLabel = stageIndex >= 0
    ? `Phase ${phase} of 3`
    : stage === 'completed' ? 'Ready' : 'Finishing';
  const track = $('workflow-progress-track');
  track.setAttribute('aria-valuenow', String(phase));
  $('workflow-phase').textContent = phaseLabel;
  $('workflow-elapsed').textContent = `Elapsed ${formatWorkflowDuration(Date.now() - workflowStartedAt)}`;
  $('workflow-progress-hint').textContent = stage === 'analysis'
    ? `Checking the source-backed findings. This AI step can take a while. In this phase for ${formatWorkflowDuration(Date.now() - workflowStageStartedAt)}.`
    : stage === 'lesson'
      ? `Writing the lesson from the research. In this phase for ${formatWorkflowDuration(Date.now() - workflowStageStartedAt)}.`
      : stage === 'research'
        ? `Gathering sources for your lesson. In this phase for ${formatWorkflowDuration(Date.now() - workflowStageStartedAt)}.`
        : stage === 'slides'
          ? 'Your lesson is ready; slide design is continuing in the background.'
          : stage === 'completed'
            ? 'Your lesson and downloads are ready.'
            : stage === 'failed'
              ? 'The lesson workflow stopped before the presenter was ready.'
              : 'Starting the lesson workflow.';
  $('loading-step').textContent = WORKFLOW_STAGE_LABELS[stage]
    || workflow.messages?.at(-1)?.message
    || 'Preparing your learning package...';
}

function formatWorkflowDuration(milliseconds) {
  const totalSeconds = Math.floor(Math.max(0, milliseconds) / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = String(totalSeconds % 60).padStart(2, '0');
  return `${minutes}:${seconds}`;
}
function toggleScriptArea() {
  const area = $('script-area');
  area.classList.toggle('hidden');
  updateScriptClearBtn();
}

function triggerSyllabusUpload() {
  const fileInput = $('syllabus-file-input');
  if (fileInput) fileInput.click();
}

function updateScriptClearBtn() {
  const scriptVal = $('user-script') ? $('user-script').value : '';
  const clearBtn = $('btn-clear-script');
  if (clearBtn) {
    clearBtn.style.display = scriptVal.trim() ? 'inline-block' : 'none';
  }
}

function clearScriptArea() {
  const textarea = $('user-script');
  if (textarea) {
    textarea.value = '';
    updateScriptClearBtn();
  }
  const fileInput = $('syllabus-file-input');
  if (fileInput) fileInput.value = '';
  showToast('Syllabus input cleared', 'info');
}

async function handleSyllabusFileUpload(event) {
  const file = event.target.files && event.target.files[0];
  if (!file) return;

  const area = $('script-area');
  if (area && area.classList.contains('hidden')) {
    area.classList.remove('hidden');
  }

  showToast(`Reading "${file.name}"...`, 'info');

  try {
    const ext = file.name.split('.').pop().toLowerCase();
    let extractedText = '';

    if (ext === 'pdf') {
      const buffer = await file.arrayBuffer();
      const bytes = new Uint8Array(buffer);
      let raw = '';
      for (let i = 0; i < bytes.length; i++) {
        const b = bytes[i];
        if (b >= 32 && b <= 126) {
          raw += String.fromCharCode(b);
        } else if (b === 10 || b === 13) {
          raw += ' ';
        }
      }
      const matches = raw.match(/\(([^()]{2,})\)/g);
      if (matches && matches.length > 0) {
        extractedText = matches
          .map(m => m.slice(1, -1))
          .filter(t => !/^(Identity|Type1|Font|ProcSet|Annots|Catalog)/i.test(t))
          .join(' ')
          .replace(/\\n/g, ' ')
          .replace(/\s+/g, ' ')
          .trim();
      }
      if (!extractedText || extractedText.length < 30) {
        const words = raw.match(/[a-zA-Z]{3,}/g) || [];
        extractedText = words.slice(0, 300).join(' ');
      }
    } else {
      extractedText = await file.text();
    }

    if (!extractedText.trim()) {
      showToast('Could not extract text from this file. Try pasting the text instead.', 'warning');
      return;
    }

    // Limit extracted text to the first 3000 chars (~500 words outline) so requests don't exceed AI limits
    const isTruncated = extractedText.length > 3000;
    const finalScript = isTruncated ? extractedText.slice(0, 3000).trim() + '\n... [Outline truncated to key points for AI processing]' : extractedText.trim();

    const textarea = $('user-script');
    if (textarea) {
      textarea.value = finalScript;
      updateScriptClearBtn();
      const wordCount = finalScript.split(/\s+/).length;
      if (isTruncated) {
        showToast(`📄 Loaded "${file.name}" (First ~${wordCount} words used as outline)`, 'success');
      } else {
        showToast(`📄 Loaded "${file.name}" (${wordCount} words) into syllabus outline!`, 'success');
      }

      // If topic input is empty, auto-populate from file content or filename
      if (!$('topic-input').value.trim()) {
        const detected = extractTopicFromNotes(finalScript) || file.name.replace(/\.[^/.]+$/, '').replace(/[_-]+/g, ' ').trim();
        if (detected) {
          $('topic-input').value = detected;
        }
      }
    }
  } catch (err) {
    showToast('Failed to read file: ' + err.message, 'error');
  }
}

// ── Topic Extraction Helper ──────────────────────────────────────────────────
function extractTopicFromNotes(text) {
  if (!text || !text.trim()) return '';
  const lines = text.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  for (const line of lines) {
    const headingMatch = line.match(/^(?:#+\s*|(?:topic|subject|title|course|lecture|syllabus|chapter|module)\s*[:\-]\s*)(.+)$/i);
    if (headingMatch && headingMatch[1].trim()) {
      return headingMatch[1].replace(/[*_#"`]/g, '').trim().slice(0, 80);
    }
  }
  for (const line of lines) {
    const clean = line.replace(/^[^a-zA-Z0-9]+/, '').replace(/[*_#"`]/g, '').trim();
    if (clean.length >= 4 && !clean.toLowerCase().startsWith('http')) {
      if (clean.length > 70) {
        return clean.slice(0, 70).replace(/\s+\S*$/, '');
      }
      return clean;
    }
  }
  return 'Lecture Curriculum Notes';
}

// ── Generate ───────────────────────────────────────────────────────────────────
async function handleGenerate() {
  let topic  = $('topic-input').value.trim();
  const script = $('user-script').value.trim();
  const educationalLevel = $('educational-level')?.value || 'Undergraduate';
  const learningObjectives = ($('learning-objectives')?.value || '')
    .split(/\r?\n/)
    .map(objective => objective.trim())
    .filter(Boolean);

  // If user pasted or uploaded lecture notes without explicitly typing a topic,
  // automatically extract the topic from the notes so generation proceeds smoothly!
  if (!topic && script) {
    topic = extractTopicFromNotes(script);
    $('topic-input').value = topic;
    showToast(`Detected topic from notes: "${topic}"`, 'info', 3000);
  }

  if (!topic) {
    showError('Please enter a topic or add lecture notes/syllabus to generate.');
    return;
  }

  hideError();
  $('btn-generate').disabled = true;

  // Show loading screen
  $('loading-screen').classList.remove('hidden');
  workflowStartedAt = Date.now();
  workflowStageStartedAt = workflowStartedAt;
  workflowProgressStage = '';
  $('workflow-progress-track').classList.remove('hidden');
  renderWorkflowProgress({ current_stage: 'queued', stages: {} });
  let lessonLaunched = false;

  try {
    const response = await fetch('/api/workflows', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({
        topic,
        user_script: script || null,
        persona: selectedPersona,
        educational_level: educationalLevel,
        learning_objectives: learningObjectives,
      }),
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: 'Unknown error' }));
      throw new Error(err.detail || `Server error ${response.status}`);
    }

    const workflow = await response.json();
    activeWorkflowId = workflow.workflow_id;
    const deadline = Date.now() + 8 * 60 * 1000;
    let workflowCompleted = false;
    while (Date.now() < deadline) {
      const statusResponse = await fetch(workflow.status_url);
      if (!statusResponse.ok) {
        throw new Error(`Could not read workflow progress (${statusResponse.status}).`);
      }
      const status = await statusResponse.json();
      renderWorkflowProgress(status);
      if (status.status === 'failed') {
        if (lessonLaunched) {
          showToast(`The lesson is ready, but background materials failed: ${status.error}`, 'warning');
          break;
        }
        throw new Error(status.error || 'The lesson workflow failed.');
      }
      if (status.lesson && !lessonLaunched) {
        presentGeneratedLesson(status.lesson);
        lessonLaunched = true;
        $('loading-screen').classList.add('hidden');
        $('btn-generate').disabled = false;
        showToast('Lesson ready. Slides, lecturer notes, and assessments are finishing in the background.', 'info');
      }
      if (status.status === 'completed' && status.lesson) {
        if (activeWorkflowId === workflow.workflow_id) {
          applyCompletedWorkflowPackage(status);
        }
        workflowCompleted = true;
        break;
      }
      await new Promise(resolve => setTimeout(resolve, 900));
    }
    if (!lessonLaunched) {
      throw new Error('Lesson generation is taking too long. Check your provider quotas and try again.');
    }
    if (!workflowCompleted && Date.now() >= deadline) {
      showToast('The lesson is ready. The downloadable slides and extra materials are still processing.', 'info');
    }
  } catch (err) {
    $('loading-screen').classList.add('hidden');
    $('btn-generate').disabled = false;
    if (lessonLaunched) {
      showToast(`The lesson is ready, but background updates stopped: ${err.message}`, 'warning');
      return;
    }
    showError(friendlyError(err.message));
  }
}

function presentGeneratedLesson(lesson) {
  const savedPresenter = localStorage.getItem('learnai_presenter');
  selectedPresenterKey = PRESENTER_OPTIONS.some(option => option.key === savedPresenter)
    ? savedPresenter
    : 'nova';
  const switchPresenter = window.LearnAIAvatars?.switchCharacter
    || window.switchAvatarCharacter;
  if (typeof switchPresenter !== 'function') {
    throw new Error('Presenter assets did not load. Refresh the page and try again.');
  }
  switchPresenter(selectedPresenterKey);
  applyPresenterVoice(false);
  launchPlayer(lesson);
}

function applyCompletedWorkflowPackage(workflow) {
  if (!workflow.lesson || !currentLesson || activeWorkflowId !== workflow.workflow_id) return;
  currentLesson = workflow.lesson;
  currentLessonSavedFilename = workflow.saved_filename || null;
  renderLessonScript();
  renderSection(currentSection);

  const questions = getAssessmentQuestions();
  const quizButton = $('btn-quiz');
  const quizBadge = $('quiz-badge-count');
  if (questions.length) {
    quizButton.classList.remove('hidden');
    quizBadge.textContent = questions.length;
    quizBadge.classList.remove('hidden');
  } else {
    quizButton.classList.add('hidden');
    quizBadge.classList.add('hidden');
  }
  showToast('Slides, lecturer narration, and assessments are ready to use.', 'success');
  if (currentLesson.workflow_warnings?.length) {
    showToast(currentLesson.workflow_warnings.join(' '), 'warning');
  }
}

/**
 * Map technical error strings to friendly messages (R10).
 */
function friendlyError(msg) {
  if (!msg) return 'An unknown error occurred. Please try again.';
  if (msg.includes('API key')) return '🔑 API key is missing or invalid. Check your .env file and restart the server.';
  if (msg.includes('Network') || msg.includes('fetch'))  return '🌐 Network error. Check your internet connection.';
  if (msg.includes('rate limit') || msg.includes('429')) return `⏳ ${msg}`;
  if (msg.includes('AI response error:')) {
    return `🤖 ${msg.replace(/^AI response error:\s*/, '')}`;
  }
  if (msg.includes('validation')) return `🤖 Lesson validation failed: ${msg}`;
  return msg;
}

// Allow pressing Enter to generate
document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  const topicInput = $('topic-input');
  if (topicInput) {
    topicInput.addEventListener('keydown', e => {
      if (e.key === 'Enter') handleGenerate();
    });
  }
  loadSavedLessons();
  setupSavedLessonsBtn();
});

function openPresenterChooser(lesson = null, savedFilename = null) {
  presenterChooserForPlayer = !lesson && Boolean(currentLesson);
  pendingLesson = lesson || currentLesson;
  pendingLessonFilename = savedFilename || null;
  const savedKey = localStorage.getItem('learnai_presenter');
  selectedPresenterKey = PRESENTER_OPTIONS.some(option => option.key === savedKey) ? savedKey : 'nova';

  const gallery = $('presenter-gallery');
  gallery.replaceChildren();

  PRESENTER_OPTIONS.forEach(presenter => {
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'presenter-gallery-card';
    card.dataset.avatarKey = presenter.key;
    card.setAttribute('aria-pressed', String(presenter.key === selectedPresenterKey));
    card.addEventListener('click', () => selectPresenter(presenter.key));

    const image = document.createElement('img');
    image.className = 'presenter-gallery-image';
    image.alt = `Illustrated avatar preview: ${presenter.name}`;
    const getPreview = window.LearnAIAvatars?.getPreviewDataUrl
      || window.getAvatarPreviewDataUrl;
    image.src = typeof getPreview === 'function'
      ? getPreview(presenter.key)
      : createPresenterPreviewFallback(presenter.name);

    const details = document.createElement('span');
    details.className = 'presenter-gallery-details';
    const name = document.createElement('strong');
    name.textContent = presenter.name;
    const specialty = document.createElement('span');
    specialty.textContent = presenter.specialty;
    const badge = document.createElement('small');
    badge.textContent = `${presenter.badge} presenter · illustrated`;
    details.append(name, specialty, badge);
    card.append(image, details);
    gallery.appendChild(card);
  });

  $('modal-presenter').classList.remove('hidden');
}

function createPresenterPreviewFallback(name) {
  const initial = name.replace(/[^a-z]/gi, '').slice(-1).toUpperCase() || 'P';
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="180" height="220" viewBox="0 0 180 220"><rect width="180" height="220" rx="18" fill="#e8eef8"/><circle cx="90" cy="82" r="42" fill="#a9bddb"/><path d="M25 210c4-48 27-72 65-72s61 24 65 72" fill="#58749c"/><text x="90" y="98" text-anchor="middle" font-family="sans-serif" font-size="38" font-weight="700" fill="#fff">${initial}</text></svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

function selectPresenter(key) {
  const presenter = PRESENTER_OPTIONS.find(option => option.key === key);
  if (!presenter) return;
  selectedPresenterKey = key;
  document.querySelectorAll('.presenter-gallery-card').forEach(card => {
    card.setAttribute('aria-pressed', String(card.dataset.avatarKey === key));
  });
}

function closePresenterChooser() {
  $('modal-presenter').classList.add('hidden');
  if (!presenterChooserForPlayer) {
    $('btn-generate').disabled = false;
  }
  pendingLesson = null;
  pendingLessonFilename = null;
  presenterChooserForPlayer = false;
}

function confirmPresenterSelection() {
  if (!pendingLesson) {
    closePresenterChooser();
    return;
  }

  const lesson = pendingLesson;
  const savedFilename = pendingLessonFilename;
  pendingLesson = null;
  pendingLessonFilename = null;
  const switchPresenter = window.LearnAIAvatars?.switchCharacter
    || window.switchAvatarCharacter;
  if (typeof switchPresenter !== 'function') {
    pendingLesson = lesson;
    showToast('Presenter assets did not load. Refresh the page and try again.', 'error');
    return;
  }
  switchPresenter(selectedPresenterKey);
  applyPresenterVoice();
  $('modal-presenter').classList.add('hidden');

  if (!presenterChooserForPlayer) {
    launchPlayer(lesson, savedFilename);
  }
  presenterChooserForPlayer = false;
}

// ── Player ─────────────────────────────────────────────────────────────────────
function launchPlayer(lesson, savedFilename = null) {
  currentLesson  = lesson;
  currentLessonSavedFilename = savedFilename;
  currentSection = 0;
  isPlaying      = false;
  const videoPreview = $('lesson-video-preview');
  if (videoPreview) {
    videoPreview.pause();
    videoPreview.removeAttribute('src');
    videoPreview.load();
  }
  $('video-preview-wrap').classList.add('hidden');
  $('btn-download-video').classList.add('hidden');
  $('btn-render-video').disabled = false;
  $('btn-render-video').innerHTML = '<span>🎬 Record Narrated Video</span>';

  // Hide hero, show player
  $('section-hero').classList.add('hidden');
  $('lesson-player').classList.remove('hidden');
  window.scrollTo(0, 0);

  // Populate header
  $('lesson-title').textContent = lesson.title;
  $('lesson-topic').textContent = lesson.topic;
  $('lesson-level').textContent = lesson.educational_level
    ? `Designed for ${lesson.educational_level}`
    : '';

  const objectivesPanel = $('lesson-objectives');
  objectivesPanel.replaceChildren();
  if (lesson.learning_objectives?.length) {
    const heading = document.createElement('strong');
    heading.textContent = 'Learning objectives: ';
    const list = document.createElement('span');
    list.textContent = lesson.learning_objectives.join(' · ');
    objectivesPanel.append(heading, list);
    objectivesPanel.classList.remove('hidden');
  } else {
    objectivesPanel.classList.add('hidden');
  }

  // Build section dots
  const dotsContainer = $('section-dots');
  dotsContainer.innerHTML = '';
  lesson.sections.forEach((section, i) => {
    const dot = document.createElement('button');
    dot.type = 'button';
    dot.className = 'dot' + (i === 0 ? ' active' : '');
    dot.title     = lesson.sections[i].heading;
    dot.setAttribute('aria-label', `Go to scene ${i + 1}: ${section.heading}`);
    dot.onclick   = () => jumpToSection(i);
    dot.id        = `dot-${i}`;
    const number = document.createElement('span');
    number.className = 'timeline-scene-number';
    number.textContent = String(i + 1).padStart(2, '0');
    const heading = document.createElement('span');
    heading.className = 'timeline-scene-heading';
    heading.textContent = section.heading;
    dot.append(number, heading);
    dotsContainer.appendChild(dot);
  });
  renderLessonScript();

  // Populate sources
  const sourcesList = $('sources-list');
  sourcesList.innerHTML = '';
  lesson.sources.forEach(src => {
    const li   = document.createElement('li');
    li.className = 'source-item';
    const a    = document.createElement('a');
    a.href     = src.url;
    a.target   = '_blank';
    a.rel      = 'noopener noreferrer';
    a.className = 'source-link';
    a.textContent = src.title;
    li.appendChild(a);
    sourcesList.appendChild(li);
  });

  // Setup quiz button & badge
  const quizBtn = $('btn-quiz');
  const quizBadge = $('quiz-badge-count');
  if (quizBtn && quizBadge) {
    const qCount = (
      lesson.assessments?.length ? lesson.assessments : lesson.quiz || []
    ).length;
    if (qCount > 0) {
      quizBtn.classList.remove('hidden');
      quizBadge.textContent = qCount;
      quizBadge.classList.remove('hidden');
    } else {
      quizBadge.classList.add('hidden');
    }
  }

  renderSection(0);
  updateNavButtons();
  loadNotesForTopic(lesson.topic);
}

// ── Student Study Notes Management ──────────────────────────────────────────
function getNotesStorageKey(topic) {
  const safeTopic = (topic || 'default').toLowerCase().replace(/[^a-z0-9]+/g, '_');
  return `learnai_notes_${safeTopic}`;
}

function loadNotesForTopic(topic) {
  const notesArea = $('student-notes');
  if (!notesArea) return;
  const saved = localStorage.getItem(getNotesStorageKey(topic)) || '';
  notesArea.value = saved;
  updateNotesWordCount(saved);
}

function handleNotesInput(val) {
  if (currentLesson && currentLesson.topic) {
    localStorage.setItem(getNotesStorageKey(currentLesson.topic), val);
  }
  updateNotesWordCount(val);
}

function updateNotesWordCount(val) {
  const countEl = $('notes-word-count');
  if (!countEl) return;
  const words = val.trim() ? val.trim().split(/\s+/).length : 0;
  countEl.textContent = `${words} ${words === 1 ? 'word' : 'words'}`;
}

function pinCurrentSlideToNotes() {
  if (!currentLesson || !currentLesson.sections) return;
  const sec = currentLesson.sections[currentSection];
  if (!sec) return;

  const notesArea = $('student-notes');
  if (!notesArea) return;

  const addition = `\n\n📌 Section ${currentSection + 1}: ${sec.heading}\n${sec.slide_content}\n`;

  notesArea.value = (notesArea.value.trim() ? notesArea.value.trim() : '') + addition;
  handleNotesInput(notesArea.value);
  notesArea.scrollTop = notesArea.scrollHeight;
  showToast(`📌 Pinned Section ${currentSection + 1} to your notes!`, 'success');
}

function clearStudentNotes() {
  if (!confirm('Clear your study notes for this lesson?')) return;
  const notesArea = $('student-notes');
  if (notesArea) {
    notesArea.value = '';
    handleNotesInput('');
  }
  showToast('Notes cleared', 'info');
}

function downloadStudentNotes() {
  if (!currentLesson) return;
  const notesArea = $('student-notes');
  const userNotes = notesArea ? notesArea.value.trim() : '';

  if (!userNotes) {
    showToast('Write some notes or click "Pin Slide Points" before exporting!', 'warning');
    return;
  }

  let doc = `# Student Study Notes: ${currentLesson.title}\n`;
  doc += `**Topic:** ${currentLesson.topic}\n`;
  doc += `**Date:** ${new Date().toLocaleDateString()}\n`;
  doc += `**Platform:** LearnAI Studio\n\n`;
  doc += `---\n\n`;
  doc += `## 📝 My Formulated Notes & Key Insights\n\n`;
  doc += `${userNotes}\n\n`;
  doc += `---\n\n`;
  doc += `*Generated during lecture on LearnAI Studio.*`;

  const blob = new Blob([doc], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  const safeFilename = (currentLesson.topic || 'notes')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_');
  a.href = url;
  a.download = `${safeFilename}_study_notes.md`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  showToast('📥 Notes exported successfully as Markdown!', 'success');
}

function renderSection(index, animate = false) {
  const section = currentLesson.sections[index];
  const designedSlide = (currentLesson.slides || [])
    .find(slide => slide.section_index === index);
  const total   = currentLesson.sections.length;
  const card    = $('slide-card');

  if (animate) {
    card.classList.add('animating');
    setTimeout(() => {
      card.classList.remove('animating');
    }, 400);
  }

  $('slide-section-badge').textContent = `Section ${index + 1} of ${total}`;
  $('slide-heading').textContent        = designedSlide?.title || section.heading;
  $('slide-content').textContent        = designedSlide?.bullets?.length
    ? designedSlide.bullets.map(bullet => `• ${bullet}`).join('\n')
    : section.slide_content;
  $('slide-caption').textContent        = '';
  $('transcript-section-label').textContent = `Scene ${index + 1}`;
  const presenterNote = (currentLesson.presenter_notes || [])
    .find(note => note.section_index === index);
  const notesPanel = $('speaker-notes-panel');
  if (notesPanel) {
    if (presenterNote?.speaker_notes) {
      $('speaker-notes-content').textContent = presenterNote.speaker_notes;
      notesPanel.classList.remove('hidden');
    } else {
      notesPanel.classList.add('hidden');
      notesPanel.open = false;
    }
  }

  // Keep the side script and timeline aligned with the active scene.
  document.querySelectorAll('.script-scene').forEach((scene, i) => {
    scene.classList.toggle('active', i === index);
  });
  document.querySelectorAll('.dot').forEach((dot, i) => {
    dot.className = 'dot';
    if (i < index)  dot.classList.add('done');
    if (i === index) dot.classList.add('active');
  });

  // Update progress bar
  const pct = ((index + 1) / total) * 100;
  $('progress-bar').style.width = `${pct}%`;
}

function renderLessonScript() {
  const script = $('lesson-transcript');
  script.replaceChildren();

  currentLesson.sections.forEach((section, index) => {
    const scene = document.createElement('button');
    scene.type = 'button';
    scene.className = `script-scene${index === currentSection ? ' active' : ''}`;
    scene.setAttribute('aria-label', `Jump to scene ${index + 1}: ${section.heading}`);
    scene.addEventListener('click', () => jumpToSection(index));

    const number = document.createElement('span');
    number.className = 'script-scene-number';
    number.textContent = String(index + 1);
    const body = document.createElement('span');
    body.className = 'script-scene-body';
    const heading = document.createElement('strong');
    heading.textContent = section.heading;
    const narration = document.createElement('span');
    const presenterNote = (currentLesson.presenter_notes || [])
      .find(note => note.section_index === index);
    narration.textContent = presenterNote?.narration || section.narration;
    body.append(heading, narration);
    scene.append(number, body);
    script.appendChild(scene);
  });
}

function updateNavButtons() {
  $('btn-prev').disabled = currentSection === 0;
  $('btn-next').disabled = currentSection === currentLesson.sections.length - 1;
}

// ── TTS Playback ───────────────────────────────────────────────────────────────
function speakSection(index, startOffset = 0) {
  const section = currentLesson?.sections[index];
  if (!section) return;
  const presenterNote = (currentLesson.presenter_notes || [])
    .find(note => note.section_index === index);
  const fullNarration = presenterNote?.narration || section.narration;

  // Immediately cancel any previous or lingering speech so audio stops with 0 latency
  window.speechSynthesis.cancel();
  stopTalking();

  currentNarrationText = fullNarration;
  currentNarrationOffset = Math.max(0, startOffset || 0);
  lastSpokenCharIndex = 0;
  isSpeechPaused = false;

  const textToSpeak = fullNarration.slice(currentNarrationOffset);
  if (!textToSpeak.trim()) {
    // Already reached end
    currentNarrationOffset = 0;
    return;
  }

  utterance       = new SpeechSynthesisUtterance(textToSpeak);
  utterance.rate  = speechRate;
  utterance.pitch = 1.0;
  if (selectedVoice) utterance.voice = selectedVoice;

  // Live caption — update as words are spoken, and sync avatar mouth
  utterance.onboundary = (event) => {
    if (event.name === 'word') {
      lastSpokenCharIndex = event.charIndex;
      const totalIndex = currentNarrationOffset + event.charIndex;
      const spoken = fullNarration.substring(0, totalIndex + (event.charLength || 0));
      $('slide-caption').textContent = '📢 ' + spoken;

      // Pass character position, the remaining text chunk, and word length
      if (typeof window.onSpeechWord === 'function') {
        window.onSpeechWord(event.charIndex, textToSpeak, event.charLength);
      }
    }
  };

  utterance.onstart = () => {
    isPlaying = true;
    isSpeechPaused = false;
    $('btn-play-pause').textContent = '⏸';
    startTalking();   // avatar.js
  };

  utterance.onend = () => {
    // If the speech was cancelled because user paused, do NOT clear caption or advance
    if (isSpeechPaused) return;

    stopTalking();    // avatar.js
    $('slide-caption').textContent = '';
    isPlaying = false;
    isSpeechPaused = false;
    pausedCharIndex = 0;
    currentNarrationOffset = 0;
    lastSpokenCharIndex = 0;
    $('btn-play-pause').textContent = '▶';

    // Auto-advance to next section
    if (currentSection < currentLesson.sections.length - 1) {
      currentSection++;
      renderSection(currentSection, true);
      updateNavButtons();
      speakSection(currentSection, 0);
    } else {
      // Lesson complete
      const recordingLesson = Boolean(videoRecordingCompletion);
      if (recordingLesson) {
        const completion = videoRecordingCompletion;
        videoRecordingCompletion = null;
        completion.resolve();
      } else {
        showToast('🎉 Lesson complete!');
      }
      $('btn-play-pause').textContent = '↺';
      if (!recordingLesson && currentLesson.quiz && currentLesson.quiz.length > 0) {
        setTimeout(() => {
          showToast('🧠 Ready to test your knowledge? Click "Quiz" above!', 'info');
        }, 1200);
      }
    }
  };

  utterance.onerror = (e) => {
    // Browsers fire 'canceled' or 'interrupted' when window.speechSynthesis.cancel() is called
    if (isSpeechPaused || e.error === 'interrupted' || e.error === 'canceled') {
      return;
    }
    stopTalking();
    isPlaying = false;
    isSpeechPaused = false;
    $('btn-play-pause').textContent = '▶';
    if (videoRecordingCompletion) {
      const completion = videoRecordingCompletion;
      videoRecordingCompletion = null;
      completion.reject(new Error(`Speech playback failed (${e.error}).`));
    } else {
      showToast('Speech error: ' + e.error, 'error');
    }
  };

  window.speechSynthesis.speak(utterance);
}

function stopSpeech() {
  isSpeechPaused = false;
  pausedCharIndex = 0;
  currentNarrationOffset = 0;
  lastSpokenCharIndex = 0;
  window.speechSynthesis.cancel();
  stopTalking();
  isPlaying = false;
  $('btn-play-pause').textContent = '▶';
}

function togglePlayPause() {
  if (!currentLesson) return;

  if (isPlaying) {
    // PAUSE:
    // 1. Mark paused state and capture the exact character offset
    isSpeechPaused = true;
    pausedCharIndex = currentNarrationOffset + lastSpokenCharIndex;
    // 2. Immediate audio termination via cancel() — bypasses buggy Chromium pause() buffer delay
    window.speechSynthesis.cancel();
    // 3. Immediate avatar silence and mouth close
    stopTalking();
    isPlaying = false;
    $('btn-play-pause').textContent = '▶';
  } else {
    // PLAY / RESUME:
    if (isSpeechPaused && pausedCharIndex > 0) {
      speakSection(currentSection, pausedCharIndex);
    } else {
      speakSection(currentSection, 0);
    }
  }
}

function prevSection() {
  if (currentSection > 0) {
    const wasPlaying = isPlaying;
    stopSpeech();
    currentSection--;
    renderSection(currentSection, true);
    updateNavButtons();
    if (wasPlaying) speakSection(currentSection, 0);
  }
}

function nextSection() {
  if (currentSection < currentLesson.sections.length - 1) {
    const wasPlaying = isPlaying;
    stopSpeech();
    currentSection++;
    renderSection(currentSection, true);
    updateNavButtons();
    if (wasPlaying) speakSection(currentSection, 0);
  }
}

function jumpToSection(index) {
  stopSpeech();
  currentSection = index;
  renderSection(index, true);
  updateNavButtons();
}

// ── Save / Load ────────────────────────────────────────────────────────────────
async function downloadSlides() {
  if (!currentLesson) return;

  const button = $('btn-export-slides');
  button.disabled = true;
  button.innerHTML = '<span>Preparing slides...</span>';
  try {
    const response = await fetch('/api/slides/pptx', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lesson: currentLesson }),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Could not create the slide deck.' }));
      throw new Error(error.detail || `Server error ${response.status}`);
    }

    const deck = await response.blob();
    if (!deck.size) throw new Error('The server returned an empty slide deck.');
    const safeFilename = (currentLesson.topic || 'lesson')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 40) || 'lesson';
    const url = URL.createObjectURL(deck);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${safeFilename}_slides.pptx`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast('Slides downloaded as a PowerPoint file.');
  } catch (error) {
    showToast(`Could not download slides: ${error.message}`, 'error');
  } finally {
    button.disabled = false;
    button.innerHTML = '<span>📥 Download Slides</span>';
  }
}

async function saveLesson() {
  if (!currentLesson) return;
  if (currentLessonSavedFilename) {
    showToast(`This package is already saved as "${currentLessonSavedFilename}".`);
    return;
  }

  try {
    const response = await fetch('/api/save', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ lesson: currentLesson, topic: currentLesson.topic }),
    });

    if (!response.ok) throw new Error('Save failed');

    const data = await response.json();
    showToast(`💾 Saved as "${data.filename}" in lessons/! Click "Saved Archive" to view anytime.`);
    loadSavedLessons(); // refresh the list
  } catch (err) {
    showToast('Could not save lesson: ' + err.message, 'error');
  }
}

async function renderLessonVideo() {
  if (!currentLesson) return;

  if (!navigator.mediaDevices?.getDisplayMedia || typeof MediaRecorder === 'undefined') {
    showToast('Narrated video recording needs a recent Chrome or Edge browser.', 'error');
    return;
  }

  const renderButton = $('btn-render-video');
  renderButton.disabled = true;
  renderButton.innerHTML = '<span>⏳ Preparing recording...</span>';
  $('btn-download-video').classList.add('hidden');
  $('video-preview-wrap').classList.add('hidden');
  stopSpeech();

  let captureStream = null;
  let micStream = null;
  let audioContext = null;
  let recorder = null;
  let recordingStopped = null;

  try {
    showToast('🎥 Pro-tip: Check "Also share audio" in the share dialog so narration is recorded!', 'info', 7000);

    // 1. Capture screen/window/tab with system/tab audio enabled
    captureStream = await navigator.mediaDevices.getDisplayMedia({
      video: { frameRate: 30 },
      audio: {
        suppressLocalAudioPlayback: false,
      },
      systemAudio: 'include',
    });

    const videoTrack = captureStream.getVideoTracks()[0];
    if (!videoTrack) throw new Error('No video stream was selected. Please try again.');

    // 2. Try to capture microphone audio as well (so speech synthesis through speakers is 100% captured)
    try {
      micStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: false,
          noiseSuppression: false,
          autoGainControl: true,
        }
      });
    } catch (micErr) {
      console.warn('Microphone stream not added (will rely on shared audio):', micErr);
    }

    // 3. Audio track mixing: mix shared audio + mic audio using Web Audio API
    const displayAudioTracks = captureStream.getAudioTracks();
    const micAudioTracks = micStream ? micStream.getAudioTracks() : [];
    let combinedTracks = [videoTrack];

    if (displayAudioTracks.length > 0 || micAudioTracks.length > 0) {
      try {
        audioContext = new (window.AudioContext || window.webkitAudioContext)();
        const dest = audioContext.createMediaStreamDestination();

        if (displayAudioTracks.length > 0) {
          const src1 = audioContext.createMediaStreamSource(new MediaStream([displayAudioTracks[0]]));
          src1.connect(dest);
        }
        if (micAudioTracks.length > 0) {
          const src2 = audioContext.createMediaStreamSource(new MediaStream([micAudioTracks[0]]));
          src2.connect(dest);
        }

        const mixedAudio = dest.stream.getAudioTracks()[0];
        if (mixedAudio) combinedTracks.push(mixedAudio);
      } catch (mixErr) {
        console.warn('Audio mixing error, using direct track:', mixErr);
        if (displayAudioTracks.length > 0) {
          combinedTracks.push(displayAudioTracks[0]);
        } else if (micAudioTracks.length > 0) {
          combinedTracks.push(micAudioTracks[0]);
        }
      }
    } else {
      showToast('⚠️ No audio tracks detected! Ensure you enabled audio in the share dialog or have a microphone active.', 'warning', 6000);
    }

    const recordingStream = new MediaStream(combinedTracks);

    const mimeType = [
      'video/webm;codecs=vp9,opus',
      'video/webm;codecs=vp8,opus',
      'video/webm',
    ].find(type => MediaRecorder.isTypeSupported(type));
    if (!mimeType) throw new Error('This browser does not support WebM video recording.');

    currentSection = 0;
    renderSection(currentSection);
    updateNavButtons();
    document.body.classList.add('lesson-recording-mode');
    await new Promise(resolve => setTimeout(resolve, 200));

    const chunks = [];
    recorder = new MediaRecorder(recordingStream, {
      mimeType,
      videoBitsPerSecond: 3_500_000,
      audioBitsPerSecond: 128_000,
    });

    recordingStopped = new Promise((resolve, reject) => {
      recorder.ondataavailable = event => {
        if (event.data.size > 0) chunks.push(event.data);
      };
      recorder.onstop = resolve;
      recorder.onerror = event => {
        const error = event.error || new Error('The browser could not record this lesson.');
        if (videoRecordingCompletion) {
          const completion = videoRecordingCompletion;
          videoRecordingCompletion = null;
          completion.reject(error);
        }
        reject(error);
      };
    });
    recordingStopped.catch(() => {});
    recorder.start(1000);

    const speechFinished = new Promise((resolve, reject) => {
      videoRecordingCompletion = { resolve, reject };
    });
    videoTrack.onended = () => {
      if (videoRecordingCompletion) {
        const completion = videoRecordingCompletion;
        videoRecordingCompletion = null;
        completion.reject(new Error('Screen sharing stopped before the lesson finished.'));
        stopSpeech();
      }
    };

    speakSection(0);
    await speechFinished;
    if (recorder.state === 'recording') recorder.stop();
    await recordingStopped;

    const blob = new Blob(chunks, { type: mimeType });
    if (blob.size === 0) throw new Error('The browser produced an empty video file.');
    if (recordedVideoUrl) URL.revokeObjectURL(recordedVideoUrl);
    recordedVideoUrl = URL.createObjectURL(blob);
    const safeFilename = (currentLesson.topic || 'lesson')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '')
      .slice(0, 40) || 'lesson';

    const downloadLink = $('btn-download-video');
    downloadLink.href = recordedVideoUrl;
    downloadLink.download = `${safeFilename}_lesson.webm`;
    downloadLink.classList.remove('hidden');

    const preview = $('lesson-video-preview');
    preview.src = recordedVideoUrl;
    $('video-preview-wrap').classList.remove('hidden');
    showToast('🎉 Narrated lesson video with audio is ready! Preview or download below.', 'success', 6000);
  } catch (err) {
    if (videoRecordingCompletion) {
      videoRecordingCompletion = null;
    }
    if (err.name !== 'NotAllowedError' && err.name !== 'AbortError') {
      showToast(`Could not record lesson: ${err.message}`, 'error');
    }
  } finally {
    videoRecordingCompletion = null;
    stopSpeech();
    if (recorder?.state === 'recording') recorder.stop();
    if (audioContext && audioContext.state !== 'closed') {
      try { audioContext.close(); } catch (e) {}
    }
    if (micStream) {
      micStream.getTracks().forEach(track => track.stop());
    }
    if (captureStream) {
      captureStream.getTracks().forEach(track => track.stop());
    }
    document.body.classList.remove('lesson-recording-mode');
    renderButton.disabled = false;
    renderButton.innerHTML = '<span>🎬 Record Narrated Video</span>';
  }
}

async function loadSavedLessons() {
  try {
    const response = await fetch('/api/lessons');
    if (!response.ok) return;
    const lessons = await response.json();

    const list = $('saved-lessons-list');
    if (!list) return;

    if (lessons.length === 0) {
      list.innerHTML = '<p class="empty-state">No saved lessons yet. Generate and save one!</p>';
      return;
    }

    list.innerHTML = '';
    lessons.forEach(saved => {
      const item = document.createElement('div');
      item.className = 'saved-lesson-item';
      item.innerHTML = `
        <div class="saved-lesson-info">
          <div class="saved-lesson-title">${escapeHtml(saved.title)}</div>
          <div class="saved-lesson-topic">📌 ${escapeHtml(saved.topic)}</div>
        </div>
        <div class="saved-lesson-actions">
          <button class="btn-outline btn-sm" onclick="loadLesson('${escapeHtml(saved.filename)}')">Load</button>
          <button class="btn-ghost btn-sm btn-delete" onclick="deleteLesson('${escapeHtml(saved.filename)}', event)" title="Delete lesson">🗑️</button>
        </div>
      `;
      list.appendChild(item);
    });
  } catch (err) {
    // Silently fail — list is non-critical
  }
}

async function deleteLesson(filename, event) {
  if (event) event.stopPropagation();
  if (!confirm(`Delete "${filename}"?`)) return;

  try {
    const response = await fetch(`/api/lessons/${encodeURIComponent(filename)}`, {
      method: 'DELETE',
    });
    if (!response.ok) throw new Error('Could not delete');
    showToast('🗑️ Lesson deleted');
    loadSavedLessons();
  } catch (err) {
    showToast('Delete failed: ' + err.message, 'error');
  }
}

async function loadLesson(filename) {
  activeWorkflowId = null;
  closeSavedModal();
  $('loading-screen').classList.remove('hidden');
  $('loading-step').textContent = 'Loading saved lesson from the local archive...';
  $('workflow-progress-track').classList.add('hidden');
  $('workflow-phase').textContent = 'Saved lesson';
  $('workflow-elapsed').textContent = '';
  $('workflow-progress-hint').textContent = 'Opening the archived lesson without an AI request.';

  try {
    const response = await fetch(`/api/load/${encodeURIComponent(filename)}`);
    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: 'Load failed' }));
      throw new Error(err.detail);
    }
    const lesson = await response.json();
    $('loading-screen').classList.add('hidden');
    openPresenterChooser(lesson, filename);
    showToast('📂 Lesson loaded!');
  } catch (err) {
    $('loading-screen').classList.add('hidden');
    showToast('Could not load lesson: ' + err.message, 'error');
  }
}

// ── Saved Lessons Modal ────────────────────────────────────────────────────────
function setupSavedLessonsBtn() {
  const btn = $('btn-saved-lessons');
  if (btn) btn.addEventListener('click', openSavedModal);
}

function openSavedModal() {
  loadSavedLessons();
  $('modal-saved').classList.remove('hidden');
}

function closeSavedModal(event) {
  // Called from backdrop click (event present) or close button (no event)
  if (event && event.target !== $('modal-saved')) return;
  $('modal-saved').classList.add('hidden');
}

function closeSavedModalBtn() {
  $('modal-saved').classList.add('hidden');
}

// ── Navigation ─────────────────────────────────────────────────────────────────
function goHome() {
  stopSpeech();
  $('lesson-player').classList.add('hidden');
  $('section-hero').classList.remove('hidden');
  $('btn-generate').disabled = false;
  $('topic-input').value     = '';
  currentLesson = null;
  currentLessonSavedFilename = null;
}

// ── Script Panel Toggle ─────────────────────────────────────────────────────
function toggleScriptPanel() {
  const panel = $('lesson-script-panel');
  const main  = $('player-main');
  if (!panel || !main) return;
  const isOpen = panel.classList.toggle('script-panel-open');
  if (isOpen) {
    main.style.gridTemplateColumns = '240px minmax(0,1fr) 280px';
  } else {
    main.style.gridTemplateColumns = '';
  }
  const btn = $('btn-toggle-script-panel');
  if (btn) btn.classList.toggle('btn-active', isOpen);
}

// ── Security utility ───────────────────────────────────────────────────────────
function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

// ── Interactive Quiz (Bonus Feature) ──────────────────────────────────────────
let currentQuizIndex = 0;
let quizScore = 0;
let quizAnswered = false;
let assessmentResponses = [];

function getAssessmentQuestions() {
  if (currentLesson?.assessments?.length) return currentLesson.assessments;
  return (currentLesson?.quiz || []).map(question => ({
    ...question,
    question_type: 'multiple_choice',
  }));
}

function openQuizModal() {
  if (!currentLesson || getAssessmentQuestions().length === 0) {
    showToast('No quiz questions available for this lesson.', 'warning');
    return;
  }
  currentQuizIndex = 0;
  quizScore = 0;
  quizAnswered = false;
  assessmentResponses = [];
  renderQuizQuestion();
  $('modal-quiz').classList.remove('hidden');
}

function closeQuizModal(event) {
  // Called from backdrop click (event present) or close button (no event)
  if (event && event.target !== $('modal-quiz')) return;
  $('modal-quiz').classList.add('hidden');
}

function closeQuizModalBtn() {
  $('modal-quiz').classList.add('hidden');
}

function renderQuizQuestion() {
  const container = $('quiz-modal-body');
  const questions = getAssessmentQuestions();
  const q = questions[currentQuizIndex];
  quizAnswered = false;

  const total = questions.length;
  const progressPct = ((currentQuizIndex + 1) / total) * 100;
  const isMultipleChoice = q.question_type === 'multiple_choice';
  const answerEntry = isMultipleChoice
    ? `<div class="quiz-options-list" id="quiz-options-list">
        ${q.options.map((opt, i) => `
          <button class="quiz-option-btn" id="quiz-opt-${i}" onclick="selectQuizOption(${i})">
            <span class="opt-letter">${String.fromCharCode(65 + i)}</span>
            <span class="opt-text">${escapeHtml(opt)}</span>
          </button>
        `).join('')}
      </div>`
    : `<label class="assessment-answer-label" for="assessment-answer">Your response</label>
      <textarea id="assessment-answer" class="script-textarea assessment-answer" rows="4" placeholder="Write your answer, then compare it with the suggested response."></textarea>
      <button class="btn-primary assessment-submit" onclick="submitOpenAssessment()">Check suggested answer</button>`;

  container.innerHTML = `
    <div class="quiz-progress-wrap">
      <div class="quiz-progress-meta">
        <span class="quiz-progress-text">Question ${currentQuizIndex + 1} of ${total}</span>
        <span class="quiz-score-live">Score: ${quizScore}</span>
      </div>
      <div class="quiz-progress-bar">
        <div class="quiz-progress-fill" style="width: ${progressPct}%"></div>
      </div>
    </div>
    <div class="quiz-question-text">${escapeHtml(q.question)}</div>
    ${q.learning_objective ? `<p class="assessment-objective">Objective: ${escapeHtml(q.learning_objective)}</p>` : ''}
    ${answerEntry}
    <div id="quiz-feedback" class="quiz-feedback hidden"></div>
    <div class="quiz-footer-actions">
      <button id="btn-quiz-next" class="btn-primary hidden" onclick="nextQuizQuestion()">
        ${currentQuizIndex < total - 1 ? 'Next Question →' : 'See Final Score 🏆'}
      </button>
    </div>
  `;
}

function selectQuizOption(chosenIdx) {
  if (quizAnswered) return;
  quizAnswered = true;

  const q = getAssessmentQuestions()[currentQuizIndex];
  const isCorrect = (chosenIdx === q.correct_index);
  if (isCorrect) quizScore++;
  assessmentResponses[currentQuizIndex] = {
    question: q.question,
    question_type: q.question_type,
    selected_option: q.options[chosenIdx],
    is_correct: isCorrect,
  };

  // Highlight choices
  q.options.forEach((_, i) => {
    const btn = $(`quiz-opt-${i}`);
    if (!btn) return;
    btn.disabled = true;
    if (i === q.correct_index) {
      btn.classList.add('correct');
    } else if (i === chosenIdx) {
      btn.classList.add('incorrect');
    }
  });

  // Display feedback explanation
  const fb = $('quiz-feedback');
  fb.className = `quiz-feedback ${isCorrect ? 'fb-correct' : 'fb-incorrect'}`;
  fb.innerHTML = `
    <div class="fb-title">${isCorrect ? '✅ Correct!' : '❌ Not quite!'}</div>
    <div class="fb-explanation">${escapeHtml(q.explanation)}</div>
  `;
  fb.classList.remove('hidden');

  // Reveal Next/Finish button
  $('btn-quiz-next').classList.remove('hidden');
}

function submitOpenAssessment() {
  if (quizAnswered) return;
  const q = getAssessmentQuestions()[currentQuizIndex];
  const answer = $('assessment-answer').value.trim();
  if (!answer) {
    showToast('Write a response before checking the suggested answer.', 'warning');
    return;
  }
  quizAnswered = true;
  assessmentResponses[currentQuizIndex] = {
    question: q.question,
    question_type: q.question_type,
    response: answer,
  };
  $('assessment-answer').disabled = true;
  $('assessment-answer').classList.add('assessment-reviewed');
  const fb = $('quiz-feedback');
  fb.className = 'quiz-feedback fb-correct';
  fb.innerHTML = `
    <div class="fb-title">Compare with this suggested response</div>
    <div class="fb-explanation">${escapeHtml(q.expected_answer)}</div>
    <div class="fb-explanation">${escapeHtml(q.explanation)}</div>
  `;
  fb.classList.remove('hidden');
  $('btn-quiz-next').classList.remove('hidden');
}

function nextQuizQuestion() {
  const total = getAssessmentQuestions().length;
  if (currentQuizIndex < total - 1) {
    currentQuizIndex++;
    renderQuizQuestion();
  } else {
    renderQuizResults();
  }
}

function renderQuizResults() {
  const container = $('quiz-modal-body');
  const questions = getAssessmentQuestions();
  const autoGradedCount = questions.filter(question => question.question_type === 'multiple_choice').length;
  const openEndedCount = questions.length - autoGradedCount;
  const pct = autoGradedCount ? Math.round((quizScore / autoGradedCount) * 100) : 0;
  const result = {
    title: currentLesson.title,
    topic: currentLesson.topic,
    completed_at: new Date().toISOString(),
    multiple_choice_score: quizScore,
    multiple_choice_total: autoGradedCount,
    responses: assessmentResponses,
  };
  try {
    localStorage.setItem(
      `${getNotesStorageKey(currentLesson.topic)}_assessment_result`,
      JSON.stringify(result),
    );
  } catch (error) {
    showToast(`Could not save your assessment result in this browser: ${error.message}`, 'error');
  }

  let medal = '🥉';
  let message = 'Good effort! Review the lesson sections and try again!';
  if (pct >= 80) {
    medal = '🏆';
    message = 'Mastery achieved! You fully understood this lesson.';
  } else if (pct >= 50) {
    medal = '🥈';
    message = 'Well done! A solid understanding of the core concepts.';
  }

  container.innerHTML = `
    <div class="quiz-results-card">
      <div class="results-medal">${medal}</div>
      <h3 class="results-score">${quizScore} / ${autoGradedCount} Multiple-choice correct${autoGradedCount ? ` (${pct}%)` : ''}</h3>
      <p class="results-msg">${autoGradedCount ? message : 'Review your written responses against the suggested answers.'}</p>
      ${openEndedCount ? `<p class="assessment-review-count">${openEndedCount} written-response item${openEndedCount === 1 ? '' : 's'} are for self-review.</p>` : ''}
      <div class="results-actions">
        <button class="btn-primary" onclick="openQuizModal()">🔄 Retake Quiz</button>
        <button class="btn-outline" onclick="exportStudyGuide()">📥 Download Study Guide</button>
        <button class="btn-ghost" onclick="closeQuizModalBtn()">Close</button>
      </div>
    </div>
  `;

  if (pct >= 70 && typeof setAvatarMood === 'function') {
    setAvatarMood('celebrate');
  }
}

// ── Study Guide Export (Bonus Feature) ─────────────────────────────────────────
function exportStudyGuide() {
  if (!currentLesson) {
    showToast('Generate or load a lesson first!', 'warning');
    return;
  }

  let md = `# Study Guide: ${currentLesson.title}\n\n`;
  md += `**Topic:** ${currentLesson.topic}\n`;
  if (currentLesson.educational_level) md += `**Educational level:** ${currentLesson.educational_level}\n`;
  md += `**Date:** ${new Date().toLocaleDateString()}\n`;
  md += `**Generated by:** LearnAI Studio\n\n`;
  if (currentLesson.learning_objectives?.length) {
    md += `## Learning Objectives\n\n`;
    currentLesson.learning_objectives.forEach(objective => {
      md += `- ${objective}\n`;
    });
    md += '\n';
  }
  md += `---\n\n`;

  md += `## 📖 Lesson Outline & Slide Notes\n\n`;
  currentLesson.sections.forEach((sec, i) => {
    const slide = (currentLesson.slides || []).find(item => item.section_index === i);
    const presenterNote = (currentLesson.presenter_notes || [])
      .find(item => item.section_index === i);
    md += `### Section ${i + 1}: ${sec.heading}\n\n`;
    md += `**Slide Points:**\n`;
    (slide?.bullets || sec.slide_content.split('\n')).forEach(line => {
      const trimmed = line.replace(/^[\s•*-]+/, '').trim();
      if (trimmed) md += `- ${trimmed}\n`;
    });
    if (slide?.visual_guidance) md += `\n**Visual suggestion:** ${slide.visual_guidance}\n`;
    md += `\n**Spoken Narration Transcript:**\n>${presenterNote?.narration || sec.narration}\n\n`;
    if (presenterNote?.speaker_notes) {
      md += `**Lecturer Speaker Notes:**\n${presenterNote.speaker_notes}\n\n`;
    }
  });

  const assessments = currentLesson.assessments || [];
  if (assessments.length) {
    md += `---\n\n## 🧠 Assessments\n\n`;
    assessments.forEach((item, index) => {
      md += `### ${index + 1}. ${item.question_type.replace('_', ' ').toUpperCase()}\n\n`;
      md += `${item.question}\n\n`;
      if (item.options?.length) {
        item.options.forEach((option, optionIndex) => {
          const letter = String.fromCharCode(65 + optionIndex);
          const correct = optionIndex === item.correct_index ? ' *(Correct Answer)*' : '';
          md += `- [${letter}] ${option}${correct}\n`;
        });
      } else if (item.expected_answer) {
        md += `**Suggested answer:** ${item.expected_answer}\n`;
      }
      if (item.learning_objective) md += `\n**Objective:** ${item.learning_objective}\n`;
      md += `\n*Explanation:* ${item.explanation}\n\n`;
    });
  } else if (currentLesson.quiz?.length) {
    md += `---\n\n## 🧠 Comprehension Check (Quiz Questions)\n\n`;
    currentLesson.quiz.forEach((q, i) => {
      md += `**Question ${i + 1}:** ${q.question}\n\n`;
      q.options.forEach((opt, optIdx) => {
        const letter = String.fromCharCode(65 + optIdx);
        const check = optIdx === q.correct_index ? ' *(Correct Answer)*' : '';
        md += `- [${letter}] ${opt}${check}\n`;
      });
      md += `\n*Explanation:* ${q.explanation}\n\n`;
    });
  }

  md += `---\n\n## 📚 Academic & Online Sources\n\n`;
  currentLesson.sources.forEach((src, i) => {
    md += `${i + 1}. [${src.title}](${src.url})\n`;
  });

  // Trigger download as a clean Markdown file
  const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  const safeFilename = (currentLesson.topic || 'Lesson')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .slice(0, 40);
  a.href = url;
  a.download = `${safeFilename}_study_guide.md`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);

  showToast('📥 Study guide downloaded!');
}

// ── Keyboard Shortcuts (Space=Play/Pause, Arrows=Nav, Q=Quiz) ────────────────
document.addEventListener('keydown', (e) => {
  if (['INPUT', 'TEXTAREA'].includes(e.target.tagName)) return;

  if (e.code === 'Space') {
    e.preventDefault();
    togglePlayPause();
  } else if (e.code === 'ArrowRight') {
    e.preventDefault();
    nextSection();
  } else if (e.code === 'ArrowLeft') {
    e.preventDefault();
    prevSection();
  } else if (e.key.toLowerCase() === 'q') {
    if (currentLesson && getAssessmentQuestions().length > 0) {
      openQuizModal();
    }
  }
});
