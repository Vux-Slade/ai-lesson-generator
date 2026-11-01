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
let currentSection  = 0;      // Index of the section being shown/played
let isPlaying       = false;  // Is TTS currently running?
let utterance       = null;   // Current SpeechSynthesisUtterance
let voices          = [];     // Available TTS voices
let selectedVoice   = null;   // Currently chosen SpeechSynthesisVoice
let speechRate      = 1.0;    // Playback speed multiplier

// ── DOM Shortcuts ──────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);

// ── Voices — load available voices (async in some browsers) ───────────────────
function loadVoices() {
  voices = window.speechSynthesis.getVoices();
  const sel = $('voice-select');
  if (!sel) return;

  sel.innerHTML = '';
  if (voices.length === 0) {
    sel.innerHTML = '<option value="">Default voice</option>';
    return;
  }

  // Prefer English voices at the top
  const englishVoices = voices.filter(v => v.lang.startsWith('en'));
  const otherVoices   = voices.filter(v => !v.lang.startsWith('en'));
  const ordered       = [...englishVoices, ...otherVoices];

  ordered.forEach((v, i) => {
    const opt       = document.createElement('option');
    opt.value       = i;
    opt.textContent = `${v.name} (${v.lang})`;
    sel.appendChild(opt);
  });

  selectedVoice = ordered[0] || null;
}

// SpeechSynthesis voices load asynchronously in Chrome
if (typeof speechSynthesis !== 'undefined') {
  speechSynthesis.onvoiceschanged = loadVoices;
  loadVoices();
}

function onVoiceChange() {
  const sel = $('voice-select');
  const idx = parseInt(sel.value, 10);
  const englishVoices = voices.filter(v => v.lang.startsWith('en'));
  const ordered       = [...englishVoices, ...voices.filter(v => !v.lang.startsWith('en'))];
  selectedVoice       = ordered[idx] || null;
  if (isPlaying) {
    // Restart the current section with the new voice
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
  setTimeout(() => toast.classList.add('hidden'), 3000);
}

function setLoadingStep(stepNum, text) {
  $('loading-step').textContent = text;
  ['step-1', 'step-2', 'step-3'].forEach((id, i) => {
    const el = $(id);
    el.className = 'step';
    if (i + 1 < stepNum) el.className = 'step done';
    if (i + 1 === stepNum) el.className = 'step active';
  });
}

function toggleScriptArea() {
  const area = $('script-area');
  area.classList.toggle('hidden');
}

// ── Generate ───────────────────────────────────────────────────────────────────
async function handleGenerate() {
  const topic  = $('topic-input').value.trim();
  const script = $('user-script').value.trim();

  if (!topic) {
    showError('Please enter a topic to generate a lesson.');
    return;
  }

  hideError();
  $('btn-generate').disabled = true;

  // Show loading screen
  $('loading-screen').classList.remove('hidden');
  setLoadingStep(1, 'Searching the web for current information...');

  // Animate through steps
  const stepTimer1 = setTimeout(() => setLoadingStep(2, 'Writing lesson content and narration...'), 5000);
  const stepTimer2 = setTimeout(() => setLoadingStep(3, 'Validating structure and sources...'), 18000);

  try {
    const response = await fetch('/api/generate', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ topic, user_script: script || null }),
    });

    clearTimeout(stepTimer1);
    clearTimeout(stepTimer2);

    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: 'Unknown error' }));
      throw new Error(err.detail || `Server error ${response.status}`);
    }

    const lesson = await response.json();
    $('loading-screen').classList.add('hidden');
    launchPlayer(lesson);

  } catch (err) {
    clearTimeout(stepTimer1);
    clearTimeout(stepTimer2);
    $('loading-screen').classList.add('hidden');
    $('btn-generate').disabled = false;
    showError(friendlyError(err.message));
  }
}

/**
 * Map technical error strings to friendly messages (R10).
 */
function friendlyError(msg) {
  if (!msg) return 'An unknown error occurred. Please try again.';
  if (msg.includes('API key')) return '🔑 API key is missing or invalid. Check your .env file and restart the server.';
  if (msg.includes('Network') || msg.includes('fetch'))  return '🌐 Network error. Check your internet connection.';
  if (msg.includes('rate limit') || msg.includes('429')) return '⏳ Rate limit reached. Please wait a moment and try again.';
  if (msg.includes('AI response') || msg.includes('validation')) return '🤖 The AI returned an unexpected response. The app retried automatically — please try once more.';
  return msg;
}

// Allow pressing Enter to generate
document.addEventListener('DOMContentLoaded', () => {
  const topicInput = $('topic-input');
  if (topicInput) {
    topicInput.addEventListener('keydown', e => {
      if (e.key === 'Enter') handleGenerate();
    });
  }
  loadSavedLessons();
  setupSavedLessonsBtn();
});

// ── Player ─────────────────────────────────────────────────────────────────────
function launchPlayer(lesson) {
  currentLesson  = lesson;
  currentSection = 0;
  isPlaying      = false;

  // Hide hero, show player
  $('section-hero').classList.add('hidden');
  $('lesson-player').classList.remove('hidden');

  // Populate header
  $('lesson-title').textContent = lesson.title;
  $('lesson-topic').textContent = lesson.topic;

  // Build section dots
  const dotsContainer = $('section-dots');
  dotsContainer.innerHTML = '';
  lesson.sections.forEach((_, i) => {
    const dot = document.createElement('div');
    dot.className = 'dot' + (i === 0 ? ' active' : '');
    dot.title     = lesson.sections[i].heading;
    dot.onclick   = () => jumpToSection(i);
    dot.id        = `dot-${i}`;
    dotsContainer.appendChild(dot);
  });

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

  renderSection(0);
  updateNavButtons();
}

function renderSection(index, animate = false) {
  const section = currentLesson.sections[index];
  const total   = currentLesson.sections.length;
  const card    = $('slide-card');

  if (animate) {
    card.classList.add('animating');
    setTimeout(() => {
      card.classList.remove('animating');
    }, 400);
  }

  $('slide-section-badge').textContent = `Section ${index + 1} of ${total}`;
  $('slide-heading').textContent        = section.heading;
  $('slide-content').textContent        = section.slide_content;
  $('slide-caption').textContent        = '';

  // Update dots
  document.querySelectorAll('.dot').forEach((dot, i) => {
    dot.className = 'dot';
    if (i < index)  dot.classList.add('done');
    if (i === index) dot.classList.add('active');
  });

  // Update progress bar
  const pct = ((index + 1) / total) * 100;
  $('progress-bar').style.width = `${pct}%`;
}

function updateNavButtons() {
  $('btn-prev').disabled = currentSection === 0;
  $('btn-next').disabled = currentSection === currentLesson.sections.length - 1;
}

// ── TTS Playback ───────────────────────────────────────────────────────────────
function speakSection(index) {
  const section = currentLesson.sections[index];
  if (!section) return;

  stopSpeech();

  utterance       = new SpeechSynthesisUtterance(section.narration);
  utterance.rate  = speechRate;
  utterance.pitch = 1.0;
  if (selectedVoice) utterance.voice = selectedVoice;

  // Live caption — update as words are spoken (R7)
  utterance.onboundary = (event) => {
    if (event.name === 'word') {
      const spoken = section.narration.substring(0, event.charIndex + event.charLength);
      $('slide-caption').textContent = '📢 ' + spoken;
    }
  };

  utterance.onstart = () => {
    isPlaying = true;
    $('btn-play-pause').textContent = '⏸';
    startTalking();   // avatar.js
  };

  utterance.onend = () => {
    stopTalking();    // avatar.js
    $('slide-caption').textContent = '';
    isPlaying = false;
    $('btn-play-pause').textContent = '▶';

    // Auto-advance to next section
    if (currentSection < currentLesson.sections.length - 1) {
      currentSection++;
      renderSection(currentSection, true);
      updateNavButtons();
      speakSection(currentSection);
    } else {
      // Lesson complete
      showToast('🎉 Lesson complete!');
      $('btn-play-pause').textContent = '↺';
    }
  };

  utterance.onerror = (e) => {
    stopTalking();
    isPlaying = false;
    $('btn-play-pause').textContent = '▶';
    if (e.error !== 'interrupted') {
      showToast('Speech error: ' + e.error, 'error');
    }
  };

  window.speechSynthesis.speak(utterance);
}

function stopSpeech() {
  window.speechSynthesis.cancel();
  stopTalking();
  isPlaying = false;
  $('btn-play-pause').textContent = '▶';
}

function togglePlayPause() {
  if (!currentLesson) return;

  if (isPlaying) {
    window.speechSynthesis.pause();
    stopTalking();
    isPlaying = false;
    $('btn-play-pause').textContent = '▶';
  } else {
    if (window.speechSynthesis.paused) {
      window.speechSynthesis.resume();
      startTalking();
      isPlaying = true;
      $('btn-play-pause').textContent = '⏸';
    } else {
      speakSection(currentSection);
    }
  }
}

function prevSection() {
  if (currentSection > 0) {
    stopSpeech();
    currentSection--;
    renderSection(currentSection, true);
    updateNavButtons();
    if (isPlaying) speakSection(currentSection);
  }
}

function nextSection() {
  if (currentSection < currentLesson.sections.length - 1) {
    stopSpeech();
    currentSection++;
    renderSection(currentSection, true);
    updateNavButtons();
    if (isPlaying) speakSection(currentSection);
  }
}

function jumpToSection(index) {
  stopSpeech();
  currentSection = index;
  renderSection(index, true);
  updateNavButtons();
}

// ── Save / Load ────────────────────────────────────────────────────────────────
async function saveLesson() {
  if (!currentLesson) return;

  try {
    const response = await fetch('/api/save', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ lesson: currentLesson, topic: currentLesson.topic }),
    });

    if (!response.ok) throw new Error('Save failed');

    const data = await response.json();
    showToast(`💾 Saved as "${data.filename}"`);
    loadSavedLessons(); // refresh the list
  } catch (err) {
    showToast('Could not save lesson: ' + err.message, 'error');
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
        <div>
          <div class="saved-lesson-title">${escapeHtml(saved.title)}</div>
          <div class="saved-lesson-topic">📌 ${escapeHtml(saved.topic)}</div>
        </div>
        <button class="btn-outline" onclick="loadLesson('${escapeHtml(saved.filename)}')">Load</button>
      `;
      list.appendChild(item);
    });
  } catch (err) {
    // Silently fail — list is non-critical
  }
}

async function loadLesson(filename) {
  closeSavedModal();
  $('loading-screen').classList.remove('hidden');
  setLoadingStep(3, 'Loading saved lesson...');

  try {
    const response = await fetch(`/api/load/${encodeURIComponent(filename)}`);
    if (!response.ok) {
      const err = await response.json().catch(() => ({ detail: 'Load failed' }));
      throw new Error(err.detail);
    }
    const lesson = await response.json();
    $('loading-screen').classList.add('hidden');
    launchPlayer(lesson);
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
  if (event && event.target !== $('modal-saved')) return;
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
