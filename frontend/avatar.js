/**
 * avatar.js — Futuristic Expressive SVG Avatar with Audio Visualizer.
 *
 * Features:
 * - High-tech futuristic character with clean SVG vectors & glowing gradients.
 * - Dynamic 3-shape mouth phoneme animation for realistic speaking cadence.
 * - Natural blinking with random intervals.
 * - Expressive moods: "normal", "talking", "thinking", "celebrate".
 * - Sound wave audio frequency visualizer (7 animated EQ bars).
 * - Character switcher: Nova (Cyber AI), Maya (Academic Scholar), Axel (Tech Lead).
 */

(function () {
  'use strict';

  const savedCharacter = localStorage.getItem('learnai_presenter');
  let currentCharacter = savedCharacter && ['nova', 'maya', 'axel'].includes(savedCharacter)
    ? savedCharacter
    : 'nova';
  let _mouthCycleInterval = null;   // fallback timeout handle for browsers without onboundary
  let _mouthCloseTimer   = null;    // setTimeout handle for closing mouth after a word
  let _isSpeaking = false;
  let _hasRealWordEvents = false;   // true as soon as browser fires onboundary word event

  // ── Character Definitions (Academic Faculty Presenters) ───────────────────
  const CHARACTERS = {
    nova: {
      name: 'Prof. Vance (Cybernetics & AI)',
      accent: '#e0a96d',
      accentGlow: 'rgba(224, 169, 109, 0.35)',
      skinGradStart: '#f1f5f9',
      skinGradEnd: '#cbd5e1',
      hairColor: '#1e293b',
      suitColor: '#0f172a',
      collarColor: '#d97706',
      eyeColor: '#0369a1',
      badge: '🏛️ Faculty'
    },
    maya: {
      name: 'Dr. Maya (Bio-Sciences)',
      accent: '#f59e0b',
      accentGlow: 'rgba(245, 158, 11, 0.35)',
      skinGradStart: '#fed7aa',
      skinGradEnd: '#fba558',
      hairColor: '#451a03',
      suitColor: '#4a044e',
      collarColor: '#b45309',
      eyeColor: '#78350f',
      badge: '🔬 Fellow'
    },
    axel: {
      name: 'Dean Axel (Systems Engineering)',
      accent: '#10b981',
      accentGlow: 'rgba(16, 185, 129, 0.35)',
      skinGradStart: '#fde8d8',
      skinGradEnd: '#f0c4a0',
      hairColor: '#27272a',
      suitColor: '#064e3b',
      collarColor: '#059669',
      eyeColor: '#047857',
      badge: '📐 Dean'
    }
  };

  function getAvatarSVG(charKey) {
    const c = CHARACTERS[charKey] || CHARACTERS.nova;

    return `
    <div class="avatar-stage">
      <!-- Pulsing Aura Halo -->
      <div class="avatar-aura-halo" id="avatar-aura"></div>

      <svg id="avatar-svg" viewBox="0 0 180 220" xmlns="http://www.w3.org/2000/svg" class="avatar-svg-elem">
        <defs>
          <radialGradient id="charSkin" cx="50%" cy="40%" r="65%">
            <stop offset="0%" stop-color="${c.skinGradStart}"/>
            <stop offset="100%" stop-color="${c.skinGradEnd}"/>
          </radialGradient>
          <linearGradient id="suitGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="${c.suitColor}"/>
            <stop offset="100%" stop-color="#0f172a"/>
          </linearGradient>
          <filter id="neonGlow" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="3" result="blur"/>
            <feComposite in="SourceGraphic" in2="blur" operator="over"/>
          </filter>
        </defs>

        <!-- Lectern Base Plate -->
        <ellipse cx="90" cy="205" rx="65" ry="12" fill="rgba(15,23,42,0.06)" stroke="rgba(15,23,42,0.14)" stroke-width="1"/>

        <!-- Shoulders / Cyber Suit -->
        <path d="M 32 185 Q 35 152 60 142 L 90 152 L 120 142 Q 145 152 148 185 Z"
              fill="url(#suitGrad)" stroke="${c.collarColor}" stroke-width="1.5"/>
        <path d="M 75 147 L 90 166 L 105 147" fill="none" stroke="${c.collarColor}" stroke-width="2.5" stroke-linecap="round"/>

        <!-- Neck -->
        <rect x="78" y="128" width="24" height="24" rx="8" fill="url(#charSkin)"/>

        <!-- Head Base -->
        <ellipse id="avatar-head" cx="90" cy="100" rx="46" ry="50" fill="url(#charSkin)"/>

        <!-- Hair -->
        ${charKey === 'maya' ? `
          <!-- Maya: Curly professional hair -->
          <path d="M 38 98 Q 30 50 90 42 Q 150 50 142 98 Q 152 130 138 140 Q 134 110 134 85 Q 90 55 46 85 Q 46 110 42 140 Q 28 130 38 98 Z"
                fill="${c.hairColor}"/>
        ` : charKey === 'axel' ? `
          <!-- Axel: Modern undercut -->
          <path d="M 40 92 Q 36 50 90 44 Q 144 50 140 92 Q 135 60 90 54 Q 45 60 40 92 Z"
                fill="${c.hairColor}"/>
          <path d="M 60 46 L 90 32 L 120 46" fill="none" stroke="${c.accent}" stroke-width="2" opacity="0.6"/>
        ` : `
          <!-- Nova: Sleek cyber hair with headset -->
          <path d="M 40 88 Q 38 46 90 44 Q 142 46 140 88 Q 130 58 90 54 Q 50 58 40 88 Z"
                fill="${c.hairColor}"/>
          <!-- Cyber Headset band -->
          <path d="M 40 96 Q 90 70 140 96" fill="none" stroke="${c.accent}" stroke-width="3" filter="url(#neonGlow)"/>
          <ellipse cx="40" cy="98" rx="6" ry="9" fill="${c.accent}"/>
          <ellipse cx="140" cy="98" rx="6" ry="9" fill="${c.accent}"/>
        `}

        <!-- Left Ear -->
        <ellipse cx="44" cy="102" rx="7" ry="10" fill="url(#charSkin)"/>
        <!-- Right Ear -->
        <ellipse cx="136" cy="102" rx="7" ry="10" fill="url(#charSkin)"/>

        <!-- Eyebrows -->
        <path id="brow-left" d="M 64 82 Q 74 77 84 80" fill="none" stroke="${c.hairColor}" stroke-width="3" stroke-linecap="round"/>
        <path id="brow-right" d="M 96 80 Q 106 77 116 82" fill="none" stroke="${c.hairColor}" stroke-width="3" stroke-linecap="round"/>

        <!-- Eye Left -->
        <g id="eye-left-group">
          <ellipse cx="74" cy="95" rx="10" ry="11" fill="#ffffff"/>
          <ellipse cx="75" cy="96" rx="6.5" ry="6.5" fill="${c.eyeColor}"/>
          <ellipse cx="75" cy="96" rx="3.5" ry="3.5" fill="#090d16"/>
          <ellipse cx="77" cy="93.5" rx="1.5" ry="1.5" fill="#ffffff"/>
          <!-- Eyelid for blinking -->
          <ellipse id="eyelid-left" cx="74" cy="87" rx="10" ry="2" fill="url(#charSkin)"/>
        </g>

        <!-- Eye Right -->
        <g id="eye-right-group">
          <ellipse cx="106" cy="95" rx="10" ry="11" fill="#ffffff"/>
          <ellipse cx="105" cy="96" rx="6.5" ry="6.5" fill="${c.eyeColor}"/>
          <ellipse cx="105" cy="96" rx="3.5" ry="3.5" fill="#090d16"/>
          <ellipse cx="107" cy="93.5" rx="1.5" ry="1.5" fill="#ffffff"/>
          <!-- Eyelid right -->
          <ellipse id="eyelid-right" cx="106" cy="87" rx="10" ry="2" fill="url(#charSkin)"/>
        </g>

        ${charKey === 'maya' ? `
          <!-- Stylish Scholar Glasses for Maya -->
          <rect x="61" y="87" width="25" height="18" rx="6" fill="none" stroke="#f59e0b" stroke-width="2"/>
          <rect x="94" y="87" width="25" height="18" rx="6" fill="none" stroke="#f59e0b" stroke-width="2"/>
          <path d="M 86 94 L 94 94" stroke="#f59e0b" stroke-width="2"/>
        ` : ''}

        <!-- Nose -->
        <path d="M 90 98 L 86 114 Q 90 117 94 114 Z" fill="rgba(0,0,0,0.12)"/>

        <!-- Cheek Glow -->
        <ellipse cx="62" cy="112" rx="9" ry="5" fill="#f43f5e" opacity="0.18"/>
        <ellipse cx="118" cy="112" rx="9" ry="5" fill="#f43f5e" opacity="0.18"/>

        <!-- Mouth Group (Phonemes) -->
        <g id="mouth-group">
          <!-- Closed mouth (Neutral Smile) -->
          <path id="mouth-closed" d="M 76 130 Q 90 135 104 130" fill="none" stroke="#be123c" stroke-width="2.8" stroke-linecap="round"/>

          <!-- Talking Shape 1: Moderate Open -->
          <g id="mouth-open-1" style="display:none">
            <path d="M 76 128 Q 90 142 104 128 Q 90 134 76 128 Z" fill="#881337"/>
            <rect x="81" y="129" width="18" height="4" rx="2" fill="#ffffff"/>
          </g>

          <!-- Talking Shape 2: Round 'O' -->
          <g id="mouth-open-2" style="display:none">
            <ellipse cx="90" cy="133" rx="7" ry="9" fill="#881337"/>
            <ellipse cx="90" cy="130" rx="5" ry="2" fill="#ffffff"/>
          </g>

          <!-- Talking Shape 3: Wide Smile Open -->
          <g id="mouth-open-3" style="display:none">
            <path d="M 74 127 Q 90 146 106 127 Z" fill="#881337"/>
            <rect x="79" y="128" width="22" height="4.5" rx="2" fill="#ffffff"/>
            <ellipse cx="90" cy="138" rx="8" ry="4" fill="#fda4af"/>
          </g>
        </g>
      </svg>

      <!-- Audio Frequency Visualizer Waves -->
      <div class="soundwave-container" id="soundwave-container">
        <span class="wave-bar bar-1"></span>
        <span class="wave-bar bar-2"></span>
        <span class="wave-bar bar-3"></span>
        <span class="wave-bar bar-4"></span>
        <span class="wave-bar bar-5"></span>
        <span class="wave-bar bar-6"></span>
        <span class="wave-bar bar-7"></span>
      </div>

      <div class="avatar-name" id="avatar-name">${c.name.split(' (')[0]}</div>
    </div>
    `;
  }

  function getAvatarPreviewDataUrl(charKey) {
    if (!CHARACTERS[charKey]) return '';
    const markup = getAvatarSVG(charKey).match(/<svg\b[\s\S]*?<\/svg>/);
    if (!markup) return '';
    const svg = markup[0].replace('<svg ', '<svg width="180" height="220" ');
    return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  }

  window.getAvatarPreviewDataUrl = getAvatarPreviewDataUrl;
  window.LearnAIAvatars = Object.freeze({
    getPreviewDataUrl: getAvatarPreviewDataUrl,
    switchCharacter: function (charKey) {
      window.switchAvatarCharacter(charKey);
    }
  });

  // ── Mount ──────────────────────────────────────────────────────────────────
  function mount() {
    const root = document.getElementById('avatar-root');
    if (!root) return;
    root.innerHTML = getAvatarSVG(currentCharacter);
    startBlinking();
  }

  window.switchAvatarCharacter = function (charKey) {
    if (!CHARACTERS[charKey]) return;
    currentCharacter = charKey;
    localStorage.setItem('learnai_presenter', charKey);
    const wasSpeaking = _isSpeaking;
    if (wasSpeaking) window.stopTalking();
    mount();
    if (wasSpeaking) window.startTalking();
  };

  // ── Blinking Animation ─────────────────────────────────────────────────────
  let _blinkTimer = null;
  function startBlinking() {
    clearTimeout(_blinkTimer);
    function blink() {
      const eyelidL = document.getElementById('eyelid-left');
      const eyelidR = document.getElementById('eyelid-right');
      if (!eyelidL || !eyelidR) return;

      // Close eyelids
      eyelidL.setAttribute('ry', '11');
      eyelidL.setAttribute('cy', '95');
      eyelidR.setAttribute('ry', '11');
      eyelidR.setAttribute('cy', '95');

      setTimeout(() => {
        eyelidL.setAttribute('ry', '2');
        eyelidL.setAttribute('cy', '87');
        eyelidR.setAttribute('ry', '2');
        eyelidR.setAttribute('cy', '87');
      }, 140);

      const next = 2200 + Math.random() * 3800;
      _blinkTimer = setTimeout(blink, next);
    }
    _blinkTimer = setTimeout(blink, 1800);
  }

  // ── Talking Animation & Audio Visualizer ───────────────────────────────────
  window.startTalking = function () {
    _isSpeaking = true;
    const browL = document.getElementById('brow-left');
    const browR = document.getElementById('brow-right');
    const halo  = document.getElementById('avatar-aura');

    if (halo) halo.classList.add('speaking');

    // Lift eyebrows into active speaker expression
    if (browL) browL.setAttribute('d', 'M 64 78 Q 74 73 84 77');
    if (browR) browR.setAttribute('d', 'M 96 77 Q 106 73 116 78');

    // Only start fallback cycle if browser does NOT fire word boundary events within 500ms
    clearTimeout(_mouthCycleInterval);
    _mouthCycleInterval = setTimeout(() => {
      if (_isSpeaking && !_hasRealWordEvents) {
        _runFallbackCycle();
      }
    }, 500);
  };

  // Called on every word boundary event from the TTS engine.
  // Drives mouth shape and visualizer in exact sync with word speech rhythm.
  window.onSpeechWord = function (charIndex, narrationText, charLength) {
    if (!_isSpeaking) return;

    // Browser clearly supports word boundaries — disable all fallback timers
    _hasRealWordEvents = true;
    clearTimeout(_mouthCycleInterval);
    _mouthCycleInterval = null;

    if (typeof charIndex !== 'number' || !narrationText) return;

    // Extract the word starting at charIndex
    const sliceLen = (charLength && charLength > 0) ? charLength + 1 : 12;
    const rawWord = narrationText.slice(charIndex, charIndex + sliceLen).split(/\s+/)[0] || '';

    // Check if the word ends with punctuation (comma, full stop, exclamation, question mark)
    const isSentenceEnd = /[.!?]/.test(rawWord);
    const isClauseEnd   = /[,;:]/.test(rawWord);

    // Strip punctuation to inspect letters
    const cleanLetters = rawWord.replace(/[^a-zA-Z]/g, '').toLowerCase();
    if (!cleanLetters) {
      // Pure whitespace or punctuation boundary — snap mouth shut
      _closeMouth();
      return;
    }

    // Select phoneme shape
    const firstLetter = cleanLetters[0];
    let shape = 'mouth-open-1'; // moderate consonant open
    if ('aeiou'.includes(firstLetter)) {
      shape = 'mouth-open-2';   // round open vowel
    } else if (cleanLetters.length > 5) {
      shape = 'mouth-open-3';   // wide open for longer multisyllabic words
    }

    // Mouth open duration:
    // When ending a sentence or clause, close extra fast (65-75ms) so the mouth
    // is visibly and completely resting during the speech pause!
    let openMs = 95;
    if (isSentenceEnd) {
      openMs = 65; // Snaps shut before the full-stop silence begins
    } else if (isClauseEnd) {
      openMs = 75; // Snaps shut before the comma silence begins
    }

    _triggerMouthShape(shape, openMs);
  };

  function _closeMouth() {
    clearTimeout(_mouthCloseTimer);
    _mouthCloseTimer = null;

    const closed = document.getElementById('mouth-closed');
    const s1     = document.getElementById('mouth-open-1');
    const s2     = document.getElementById('mouth-open-2');
    const s3     = document.getElementById('mouth-open-3');

    if (s1) s1.style.display = 'none';
    if (s2) s2.style.display = 'none';
    if (s3) s3.style.display = 'none';
    if (closed) closed.style.display = 'block';

    // When mouth closes (e.g. between words or at punctuation), sound bars flatten to idle
    _pulseWaveBars(false);
  }

  function _triggerMouthShape(shapeId, openMs) {
    if (!_isSpeaking) return;

    const closed = document.getElementById('mouth-closed');
    const s1     = document.getElementById('mouth-open-1');
    const s2     = document.getElementById('mouth-open-2');
    const s3     = document.getElementById('mouth-open-3');
    if (!closed) return;

    const all = [closed, s1, s2, s3];
    all.forEach(s => { if (s) s.style.display = 'none'; });

    const target = document.getElementById(shapeId || 'mouth-open-1');
    if (target) target.style.display = 'block';

    // Pulse audio frequency visualizer on voice sound
    _pulseWaveBars(true);

    // Auto-close mouth after openMs
    clearTimeout(_mouthCloseTimer);
    _mouthCloseTimer = setTimeout(() => {
      _closeMouth();
    }, openMs || 90);
  }

  function _pulseWaveBars(active) {
    const bars = document.querySelectorAll('.wave-bar');
    const halo = document.getElementById('avatar-aura');
    if (!bars || bars.length === 0) return;

    if (active && _isSpeaking) {
      if (halo) halo.classList.add('speaking');
      bars.forEach(b => {
        const h = 5 + Math.floor(Math.random() * 20);
        b.style.height = `${h}px`;
      });
    } else {
      if (halo) halo.classList.remove('speaking');
      bars.forEach(b => {
        b.style.height = '4px';
      });
    }
  }

  // Fallback for rare browsers with zero word-boundary event support
  const _FALLBACK_SHAPES = ['mouth-open-1', 'mouth-open-2', 'mouth-open-3', 'mouth-open-1'];
  let _fallbackStep = 0;

  function _runFallbackCycle() {
    clearTimeout(_mouthCycleInterval);
    if (!_isSpeaking || _hasRealWordEvents) return;

    _fallbackStep = (_fallbackStep + 1) % _FALLBACK_SHAPES.length;
    _triggerMouthShape(_FALLBACK_SHAPES[_fallbackStep], 90);

    // Schedule next flap with natural timing gap
    _mouthCycleInterval = setTimeout(() => {
      if (_isSpeaking && !_hasRealWordEvents) {
        _runFallbackCycle();
      }
    }, 180);
  }

  window.stopTalking = function () {
    _isSpeaking = false;
    clearTimeout(_mouthCycleInterval);
    clearTimeout(_mouthCloseTimer);
    _mouthCycleInterval = null;
    _mouthCloseTimer    = null;

    _closeMouth();

    const browL  = document.getElementById('brow-left');
    const browR  = document.getElementById('brow-right');
    const waves  = document.getElementById('soundwave-container');
    const halo   = document.getElementById('avatar-aura');

    if (browL) browL.setAttribute('d', 'M 64 82 Q 74 77 84 80');
    if (browR) browR.setAttribute('d', 'M 96 80 Q 106 77 116 82');

    if (waves) waves.classList.remove('active');
    if (halo)  halo.classList.remove('speaking');
    _pulseWaveBars(false);
  };

  // ── Celebrate Mood (Passing Quiz or Finishing Lesson) ─────────────────────
  window.setAvatarMood = function (mood) {
    const head = document.getElementById('avatar-head');
    const browL = document.getElementById('brow-left');
    const browR = document.getElementById('brow-right');

    if (mood === 'celebrate') {
      if (browL) browL.setAttribute('d', 'M 64 74 Q 74 70 84 74');
      if (browR) browR.setAttribute('d', 'M 96 74 Q 106 70 116 74');
      if (head) {
        head.classList.add('avatar-celebrating');
        setTimeout(() => head.classList.remove('avatar-celebrating'), 1800);
      }
    }
  };

  // Mount on DOM ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mount);
  } else {
    mount();
  }

})();
