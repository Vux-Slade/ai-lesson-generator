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
let selectedPersona = 'ted_talk'; // Teaching delivery style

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
  if (btn) btn.innerHTML = theme === 'dark' ? '☀️' : '🌙';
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
    }
  } catch (err) {
    showToast('Failed to read file: ' + err.message, 'error');
  }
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
      body:    JSON.stringify({ topic, user_script: script || null, persona: selectedPersona }),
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

  // Setup quiz button & badge
  const quizBtn = $('btn-quiz');
  const quizBadge = $('quiz-badge-count');
  if (quizBtn && quizBadge) {
    const qCount = (lesson.quiz || []).length;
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

  // Live caption — update as words are spoken, and sync avatar mouth
  utterance.onboundary = (event) => {
    if (event.name === 'word') {
      // 1. Update live caption
      const spoken = section.narration.substring(0, event.charIndex + event.charLength);
      $('slide-caption').textContent = '📢 ' + spoken;
      // 2. Drive avatar mouth in sync with actual word timing — pass char position
      //    so the avatar can pick vowel vs consonant mouth shape
      if (typeof window.onSpeechWord === 'function') {
        window.onSpeechWord(event.charIndex, section.narration);
      }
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
      if (currentLesson.quiz && currentLesson.quiz.length > 0) {
        setTimeout(() => {
          showToast('🧠 Ready to test your knowledge? Click "Quiz" above!', 'info');
        }, 1200);
      }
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
    showToast(`💾 Saved as "${data.filename}" in lessons/! Click "Saved Archive" to view anytime.`);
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

function openQuizModal() {
  if (!currentLesson || !currentLesson.quiz || currentLesson.quiz.length === 0) {
    showToast('No quiz questions available for this lesson.', 'warning');
    return;
  }
  currentQuizIndex = 0;
  quizScore = 0;
  quizAnswered = false;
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
  const questions = currentLesson.quiz;
  const q = questions[currentQuizIndex];
  quizAnswered = false;

  const total = questions.length;
  const progressPct = ((currentQuizIndex + 1) / total) * 100;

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
    <div class="quiz-options-list" id="quiz-options-list">
      ${q.options.map((opt, i) => `
        <button class="quiz-option-btn" id="quiz-opt-${i}" onclick="selectQuizOption(${i})">
          <span class="opt-letter">${String.fromCharCode(65 + i)}</span>
          <span class="opt-text">${escapeHtml(opt)}</span>
        </button>
      `).join('')}
    </div>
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

  const q = currentLesson.quiz[currentQuizIndex];
  const isCorrect = (chosenIdx === q.correct_index);
  if (isCorrect) quizScore++;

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

function nextQuizQuestion() {
  const total = currentLesson.quiz.length;
  if (currentQuizIndex < total - 1) {
    currentQuizIndex++;
    renderQuizQuestion();
  } else {
    renderQuizResults();
  }
}

function renderQuizResults() {
  const container = $('quiz-modal-body');
  const total = currentLesson.quiz.length;
  const pct = Math.round((quizScore / total) * 100);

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
      <h3 class="results-score">${quizScore} / ${total} Correct (${pct}%)</h3>
      <p class="results-msg">${message}</p>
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
  md += `**Date:** ${new Date().toLocaleDateString()}\n`;
  md += `**Generated by:** LearnAI Studio\n\n`;
  md += `---\n\n`;

  md += `## 📖 Lesson Outline & Slide Notes\n\n`;
  currentLesson.sections.forEach((sec, i) => {
    md += `### Section ${i + 1}: ${sec.heading}\n\n`;
    md += `**Slide Points:**\n`;
    sec.slide_content.split('\n').forEach(line => {
      const trimmed = line.trim();
      if (trimmed) md += `- ${trimmed}\n`;
    });
    md += `\n**Spoken Narration Transcript:**\n>${sec.narration}\n\n`;
  });

  if (currentLesson.quiz && currentLesson.quiz.length > 0) {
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
    if (currentLesson && currentLesson.quiz && currentLesson.quiz.length > 0) {
      openQuizModal();
    }
  }
});
