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

  let currentCharacter = 'nova';
  let _talkInterval = null;
  let _waveInterval = null;
  let _isSpeaking = false;

  // ── Character Definitions (Gradients & Accents) ───────────────────────────
  const CHARACTERS = {
    nova: {
      name: 'Nova (Cyber AI)',
      accent: '#6366f1',
      accentGlow: 'rgba(99, 102, 241, 0.4)',
      skinGradStart: '#e0e7ff',
      skinGradEnd: '#c7d2fe',
      hairColor: '#312e81',
      suitColor: '#1e1b4b',
      collarColor: '#4f46e5',
      eyeColor: '#06b6d4',
      badge: '🤖 AI'
    },
    maya: {
      name: 'Dr. Maya (Scholar)',
      accent: '#ec4899',
      accentGlow: 'rgba(236, 72, 153, 0.4)',
      skinGradStart: '#fed7aa',
      skinGradEnd: '#fba558',
      hairColor: '#451a03',
      suitColor: '#831843',
      collarColor: '#db2777',
      eyeColor: '#854d0e',
      badge: '👩‍🏫 Scholar'
    },
    axel: {
      name: 'Axel (Tech Lead)',
      accent: '#10b981',
      accentGlow: 'rgba(16, 185, 129, 0.4)',
      skinGradStart: '#fde8d8',
      skinGradEnd: '#f0c4a0',
      hairColor: '#18181b',
      suitColor: '#064e3b',
      collarColor: '#059669',
      eyeColor: '#10b981',
      badge: '⚡ Lead'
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

        <!-- Cyber Base Plate -->
        <ellipse cx="90" cy="205" rx="65" ry="12" fill="rgba(255,255,255,0.04)" stroke="rgba(255,255,255,0.1)" stroke-width="1"/>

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

      <!-- Character Switcher Pills -->
      <div class="avatar-char-selector">
        <button class="char-pill ${charKey === 'nova' ? 'active' : ''}" onclick="switchAvatarCharacter('nova')">🤖 Nova</button>
        <button class="char-pill ${charKey === 'maya' ? 'active' : ''}" onclick="switchAvatarCharacter('maya')">👩‍🏫 Maya</button>
        <button class="char-pill ${charKey === 'axel' ? 'active' : ''}" onclick="switchAvatarCharacter('axel')">⚡ Axel</button>
      </div>
    </div>
    `;
  }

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
    const closed = document.getElementById('mouth-closed');
    const shape1 = document.getElementById('mouth-open-1');
    const shape2 = document.getElementById('mouth-open-2');
    const shape3 = document.getElementById('mouth-open-3');
    const browL  = document.getElementById('brow-left');
    const browR  = document.getElementById('brow-right');
    const waves  = document.getElementById('soundwave-container');
    const halo   = document.getElementById('avatar-aura');

    if (!closed) return;

    if (waves) waves.classList.add('active');
    if (halo)  halo.classList.add('speaking');

    // Lift eyebrows into active speaker expression
    if (browL) browL.setAttribute('d', 'M 64 78 Q 74 73 84 77');
    if (browR) browR.setAttribute('d', 'M 96 77 Q 106 73 116 78');

    const shapes = [closed, shape1, shape2, shape3, shape1, shape3];
    let step = 0;

    clearInterval(_talkInterval);
    _talkInterval = setInterval(() => {
      // Hide all shapes
      [closed, shape1, shape2, shape3].forEach(s => { if (s) s.style.display = 'none'; });
      // Pick next phoneme shape
      step = (step + 1) % shapes.length;
      if (shapes[step]) shapes[step].style.display = 'block';
    }, 130);

    // Dynamic wave bar heights
    const bars = document.querySelectorAll('.wave-bar');
    clearInterval(_waveInterval);
    _waveInterval = setInterval(() => {
      bars.forEach(b => {
        const h = 4 + Math.floor(Math.random() * 22);
        b.style.height = `${h}px`;
      });
    }, 100);
  };

  window.stopTalking = function () {
    _isSpeaking = false;
    clearInterval(_talkInterval);
    clearInterval(_waveInterval);
    _talkInterval = null;
    _waveInterval = null;

    const closed = document.getElementById('mouth-closed');
    const shape1 = document.getElementById('mouth-open-1');
    const shape2 = document.getElementById('mouth-open-2');
    const shape3 = document.getElementById('mouth-open-3');
    const browL  = document.getElementById('brow-left');
    const browR  = document.getElementById('brow-right');
    const waves  = document.getElementById('soundwave-container');
    const halo   = document.getElementById('avatar-aura');

    if (closed) closed.style.display = 'block';
    [shape1, shape2, shape3].forEach(s => { if (s) s.style.display = 'none'; });

    if (browL) browL.setAttribute('d', 'M 64 82 Q 74 77 84 80');
    if (browR) browR.setAttribute('d', 'M 96 80 Q 106 77 116 82');

    if (waves) waves.classList.remove('active');
    if (halo)  halo.classList.remove('speaking');

    const bars = document.querySelectorAll('.wave-bar');
    bars.forEach(b => { b.style.height = '4px'; });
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
