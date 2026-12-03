/**
 * Santa Tracker Card v2.0
 * A festive command-center card showing Santa's live flight data.
 *
 * New in v2.0:
 * - Reads santa_presents_delivered_live (not _delivered)
 * - Reads santa_progress for journey percentage
 * - Distance away bar (green sleigh, house at end)
 * - ETA countdown timer (days/hours/min/sec)
 * - Presents fill icon (gift outline that fills as % increases)
 * - Santa.png avatar instead of emoji
 * - Red sleigh on main progress bar, green on distance bar
 *
 * Reads from sensors using a configurable prefix (default: 'santa'):
 *   sensor.{prefix}_tracker_data         — JSON with l/n/a/o/p/li/ni
 *   sensor.{prefix}_presents_delivered_live — presents count (live)
 *   sensor.{prefix}_progress             — presents % delivered
 *   sensor.{prefix}_distance_away        — miles from home
 *   sensor.{prefix}_eta_seconds          — ETA in seconds
 *   sensor.{prefix}_sleigh_speed_live    — speed in mph
 *   sensor.{prefix}_altitude_live        — altitude in feet
 *   sensor.{prefix}_last_destination     — last city name
 *   sensor.{prefix}_next_destination     — next city name
 *   sensor.{prefix}_cookies_eaten_live   — cookies
 *   sensor.{prefix}_mince_pies_eaten_live — mince pies
 *   sensor.{prefix}_carrots_eaten_live   — carrots
 *   sensor.{prefix}_milk_drunk_live      — milk in liters
 *   sensor.{prefix}_ho_ho_hos_live       — ho-ho-hos count
 *   sensor.{prefix}_homes_visited_live   — homes visited
 *
 * Config:
 *   type: custom:santa-tracker-card
 *   prefix: santa          # optional, default 'santa'
 *   title: Santa Tracker   # optional, default 'Santa Tracker'
 *   avatar_url: /local/santa.png  # optional, default '/local/santa.png'
 */

class SantaTrackerCard extends HTMLElement {
  constructor() {
    super();
    this._hass = null;
    this._config = {};
    this._built = false;
    this._prevPresents = null;
    this._etaInterval = null;
    this._flakes = Array.from({ length: 40 }, (_, i) => ({
      id: i,
      left: +(Math.random() * 100).toFixed(2),
      delay: +(Math.random() * 8).toFixed(2),
      duration: +(6 + Math.random() * 8).toFixed(2),
      size: +(1.5 + Math.random() * 3).toFixed(2),
      opacity: +(0.3 + Math.random() * 0.6).toFixed(2),
    }));
  }

  setConfig(config) {
    this._config = {
      prefix: 'santa',
      title: 'Santa Tracker',
      avatar_url: '/local/santa.png',
      ...config,
    };
    if (this._built) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    else this._render();
  }

  getCardSize() { return 10; }

  // ── Read sensor helpers ───────────────────────────────────
  _read(suffix) {
    const entity = `sensor.${this._config.prefix}_${suffix}`;
    const state = this._hass?.states?.[entity];
    if (!state || ['unknown', 'unavailable', ''].includes(state.state)) return null;
    return state.state;
  }

  _readInt(suffix) {
    const val = this._read(suffix);
    if (val === null) return null;
    const clean = String(val).replace(/,/g, '').replace(/\./g, '');
    const n = parseInt(clean, 10);
    return isNaN(n) ? null : n;
  }

  _readFloat(suffix) {
    const val = this._read(suffix);
    if (val === null) return null;
    const n = parseFloat(String(val).replace(/,/g, ''));
    return isNaN(n) ? null : n;
  }

  // Also read non-prefixed sensors (user has some without prefix)
  _readRaw(entityId) {
    const state = this._hass?.states?.[entityId];
    if (!state || ['unknown', 'unavailable', ''].includes(state.state)) return null;
    return state.state;
  }

  _readRawInt(entityId) {
    const val = this._readRaw(entityId);
    if (val === null) return null;
    const n = parseInt(String(val).replace(/,/g, ''), 10);
    return isNaN(n) ? null : n;
  }

  _readRawFloat(entityId) {
    const val = this._readRaw(entityId);
    if (val === null) return null;
    const n = parseFloat(String(val).replace(/,/g, ''));
    return isNaN(n) ? null : n;
  }

  _getTrackerData() {
    const data = {};

    // Parse the main JSON sensor
    const json = this._read('tracker_data');
    if (json) {
      try {
        const p = JSON.parse(json);
        data.lastCity = p.l || '';
        data.nextCity = p.n || '';
        data.lat = p.a;
        data.lon = p.o;
        data.presents = p.p;
      } catch (e) { /* ignore parse errors */ }
    }

    // Supplement with individual sensors — prefer _live for presents
    if (!data.lastCity) data.lastCity = this._read('last_destination') || '';
    if (!data.nextCity) data.nextCity = this._read('next_destination') || '';
    // CHANGED: prefer presents_delivered_live over presents_delivered
    if (data.presents === null || data.presents === undefined) {
      data.presents = this._readInt('presents_delivered_live') ?? this._readInt('presents_delivered');
    }
    data.speed = this._readInt('sleigh_speed_live');
    data.altitude = this._readInt('altitude_live');
    // CHANGED: read santa_progress instead of journey_complete_live
    data.progressPct = this._readFloat('progress') ?? this._readFloat('journey_complete_live');
    data.journeyPct = data.progressPct; // keep for backward compat
    data.cookies = this._readInt('cookies_eaten_live');
    data.mincePies = this._readInt('mince_pies_eaten_live');
    data.carrots = this._readInt('carrots_eaten_live');
    data.milk = this._readFloat('milk_drunk_live');
    data.hoHoHos = this._readInt('ho_ho_hos_live');
    data.homes = this._readInt('homes_visited_live');

    // NEW: distance away and ETA
    data.distanceAway = this._readFloat('distance_away') ?? this._readRawFloat('sensor.santa_distance_away');
    data.etaSeconds = this._readInt('eta_seconds') ?? this._readRawInt('sensor.santa_eta_seconds');

    return data;
  }

  // ── Number formatting ─────────────────────────────────────
  _fmt(n) {
    if (n === null || n === undefined) return '—';
    return Number(n).toLocaleString();
  }

  _fmtPct(n) {
    if (n === null || n === undefined) return '0';
    return n.toFixed(1);
  }

  // ── ETA countdown formatting ──────────────────────────────
  _fmtETA(seconds) {
    if (seconds === null || seconds === undefined || seconds <= 0) return 'Santa has arrived!';
    const d = Math.floor(seconds / 86400);
    const h = Math.floor((seconds % 86400) / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = Math.floor(seconds % 60);
    const parts = [];
    if (d > 0) parts.push(`${d}d`);
    parts.push(`${String(h).padStart(2, '0')}h`);
    parts.push(`${String(m).padStart(2, '0')}m`);
    parts.push(`${String(s).padStart(2, '0')}s`);
    return parts.join(' ');
  }

  // ── Build DOM ─────────────────────────────────────────────
  _build() {
    this._built = true;
    this.innerHTML = `<style>${this._styles()}</style><div class="tracker-root" id="tracker-root"></div>`;
    this._render();
  }

  _render() {
    const root = this.querySelector('#tracker-root');
    if (!root) return;

    const d = this._getTrackerData();
    const hasData = d.lastCity || d.presents !== null || d.progressPct !== null;

    if (!hasData) {
      root.innerHTML = `
        <div class="tracker-snow">${this._flakes.map(f => `<span class="flake" style="left:${f.left}%;width:${f.size}px;height:${f.size}px;opacity:${f.opacity};animation-duration:${f.duration}s;animation-delay:-${f.delay}s;"></span>`).join('')}</div>
        <div class="tracker-header">
          <img src="${this._esc(this._config.avatar_url)}" class="tracker-avatar" alt="Santa" />
          <div class="tracker-title">${this._esc(this._config.title)}</div>
        </div>
        <div class="tracker-empty">
          <div class="tracker-empty-icon">🎅</div>
          <p>Santa tracker data not available</p>
          <p class="tracker-empty-hint">Make sure your Santa Tracker sensors are set up with prefix "${this._esc(this._config.prefix)}"</p>
        </div>
      `;
      return;
    }

    const progressPct = d.progressPct ?? 0;
    const presents = d.presents ?? 0;
    const speed = d.speed ?? 0;
    const altitude = d.altitude ?? 0;
    const distanceAway = d.distanceAway ?? 0;
    const etaSeconds = d.etaSeconds ?? 0;

    // Detect presents change for pulse animation
    let pulseClass = '';
    if (this._prevPresents !== null && presents !== this._prevPresents) {
      pulseClass = ' pulse';
    }
    this._prevPresents = presents;

    // Calculate distance progress (inverse — closer to home = higher %)
    // Use a max distance of 12000 miles for the bar scale
    const maxDistance = 12000;
    const distancePct = Math.min(100, Math.max(0, ((maxDistance - distanceAway) / maxDistance) * 100));

    // Presents fill percentage for the gift icon
    const presentsFillPct = Math.min(100, Math.max(0, progressPct));

    root.innerHTML = `
      <div class="tracker-snow">${this._flakes.map(f => `<span class="flake" style="left:${f.left}%;width:${f.size}px;height:${f.size}px;opacity:${f.opacity};animation-duration:${f.duration}s;animation-delay:-${f.delay}s;"></span>`).join('')}</div>

      <div class="tracker-header">
        <img src="${this._esc(this._config.avatar_url)}" class="tracker-avatar" alt="Santa" />
        <div class="tracker-title">${this._esc(this._config.title)}</div>
      </div>

      <!-- ETA Countdown Timer -->
      ${etaSeconds > 0 ? `
      <div class="tracker-eta">
        <span class="tracker-eta-icon">⏰</span>
        <div class="tracker-eta-text">
          <span class="tracker-eta-label">Santa arrives in</span>
          <span class="tracker-eta-countdown" id="tracker-eta-countdown" data-eta="${etaSeconds}">${this._fmtETA(etaSeconds)}</span>
        </div>
      </div>
      ` : ''}

      <!-- Main Progress Bar (red sleigh) -->
      <div class="tracker-progress">
        <div class="tracker-track">
          <div class="tracker-fill" style="width:${progressPct}%"></div>
          <div class="tracker-sleigh-red" style="left:${Math.min(97, Math.max(3, progressPct))}%">🛷</div>
        </div>
        <div class="tracker-pct">${this._fmtPct(progressPct)}% complete</div>
      </div>

      <!-- Distance Away Bar (green sleigh, house at end) -->
      ${distanceAway > 0 ? `
      <div class="tracker-distance">
        <div class="tracker-track">
          <div class="tracker-fill-green" style="width:${distancePct}%"></div>
          <div class="tracker-sleigh-green" style="left:${Math.min(97, Math.max(3, distancePct))}%">🛷</div>
          <div class="tracker-house">🏠</div>
        </div>
        <div class="tracker-pct">${this._fmt(distanceAway)} miles away</div>
      </div>
      ` : ''}

      <!-- Presents Counter + Fill Icon -->
      <div class="tracker-counter${pulseClass}">
        <div class="tracker-gift-fill" style="--fill-pct:${presentsFillPct}%;">
          <svg viewBox="0 0 60 60" class="tracker-gift-svg">
            <defs>
              <clipPath id="gift-clip">
                <rect x="0" y="${60 - (60 * presentsFillPct / 100)}" width="60" height="${60 * presentsFillPct / 100}" />
              </clipPath>
            </defs>
            <rect x="5" y="15" width="50" height="40" rx="3" fill="rgba(255,255,255,0.08)" stroke="#FFD700" stroke-width="2"/>
            <rect x="3" y="12" width="54" height="8" rx="2" fill="rgba(255,255,255,0.08)" stroke="#FFD700" stroke-width="2"/>
            <rect x="26" y="12" width="8" height="43" fill="rgba(255,215,0,0.15)" stroke="#FFD700" stroke-width="2"/>
            <path d="M30 12 Q20 0 15 12 Q22 8 30 12 Q38 8 45 12 Q40 0 30 12" fill="rgba(255,215,0,0.1)" stroke="#ff4d4d" stroke-width="2"/>
            <g clip-path="url(#gift-clip)">
              <rect x="5" y="15" width="50" height="40" rx="3" fill="#ff4d4d" opacity="0.7"/>
              <rect x="3" y="12" width="54" height="8" rx="2" fill="#ff4d4d" opacity="0.7"/>
              <rect x="26" y="12" width="8" height="43" fill="#ffd93d" opacity="0.8"/>
              <path d="M30 12 Q20 0 15 12 Q22 8 30 12 Q38 8 45 12 Q40 0 30 12" fill="#ff4d4d" opacity="0.8"/>
            </g>
          </svg>
        </div>
        <div class="tracker-counter-text">
          <span class="tracker-number">${this._fmt(presents)}</span>
          <span class="tracker-label">presents delivered</span>
          <span class="tracker-label-small">${this._fmtPct(progressPct)}% of all presents</span>
        </div>
      </div>

      <!-- Last/Next stops -->
      <div class="tracker-stops">
        <div class="tracker-stop tracker-stop-last">
          <div class="tracker-stop-tag">LAST STOP</div>
          <div class="tracker-stop-city">${this._esc(d.lastCity || 'North Pole')}</div>
        </div>
        <div class="tracker-arrow">➜</div>
        <div class="tracker-stop tracker-stop-next">
          <div class="tracker-stop-tag">NEXT STOP</div>
          <div class="tracker-stop-city">${this._esc(d.nextCity || '—')}</div>
        </div>
      </div>

      <!-- Gauges -->
      <div class="tracker-gauges">
        <div class="tracker-gauge">
          <div class="tracker-gauge-label">SPEED</div>
          <div class="tracker-gauge-value-big">${this._fmt(speed)}</div>
          <div class="tracker-gauge-unit">mph</div>
        </div>
        <div class="tracker-gauge tracker-gauge-alt">
          <div class="tracker-gauge-label">ALTITUDE</div>
          <div class="tracker-gauge-value-big">${this._fmt(altitude)}</div>
          <div class="tracker-gauge-unit">feet</div>
        </div>
      </div>

      <!-- Stats grid -->
      <div class="tracker-stats">
        ${this._statCard('🍪', d.cookies, 'cookies')}
        ${this._statCard('🥧', d.mincePies, 'mince pies')}
        ${this._statCard('🥕', d.carrots, 'carrots')}
        ${this._statCard('🥛', d.milk !== null ? d.milk.toFixed(1) : null, 'liters milk')}
        ${this._statCard('🎅', d.hoHoHos, 'ho-ho-hos')}
        ${this._statCard('🏠', d.homes, 'homes visited')}
      </div>
    `;

    // Start ETA countdown timer
    this._startETACountdown(etaSeconds);
  }

  _startETACountdown(etaSeconds) {
    // Clear any existing interval
    if (this._etaInterval) {
      clearInterval(this._etaInterval);
      this._etaInterval = null;
    }

    if (etaSeconds <= 0) return;

    let remaining = etaSeconds;
    const el = this.querySelector('#tracker-eta-countdown');
    if (!el) return;

    this._etaInterval = setInterval(() => {
      remaining -= 1;
      if (remaining <= 0) {
        if (el) el.textContent = 'Santa has arrived!';
        clearInterval(this._etaInterval);
        this._etaInterval = null;
        return;
      }
      if (el) el.textContent = this._fmtETA(remaining);
    }, 1000);
  }

  _statCard(icon, value, label) {
    if (value === null || value === undefined) return '';
    return `
      <div class="tracker-stat">
        <span class="tracker-stat-icon">${icon}</span>
        <div class="tracker-stat-text">
          <div class="tracker-stat-value">${this._fmt(value)}</div>
          <div class="tracker-stat-label">${label}</div>
        </div>
      </div>
    `;
  }

  _esc(str) {
    if (!str) return '';
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#039;');
  }

  _styles() {
    return `
.tracker-root {
  font-family: 'Inter', 'Roboto', 'Segoe UI', sans-serif;
  position: relative; overflow: hidden; border-radius: 16px;
  border: 3px solid #FFD700;
  background: linear-gradient(165deg, #0b1e3f 0%, #1a3a5c 40%, #3d1f4f 100%);
  box-shadow: 0 8px 32px rgba(0,0,0,0.5), inset 0 0 40px rgba(255,215,0,0.05);
  display: flex; flex-direction: column; padding: 18px; gap: 14px;
  min-height: 580px; color: #fff;
}

/* Snow */
.tracker-snow { position: absolute; inset: 0; pointer-events: none; overflow: hidden; z-index: 0; }
.flake {
  position: absolute; top: -10px; border-radius: 50%;
  background: radial-gradient(circle, #fff 0%, rgba(255,255,255,0.6) 60%, transparent 100%);
  animation-name: fall; animation-timing-function: linear;
  animation-iteration-count: infinite;
}
@keyframes fall { from { top: -10px; } to { top: 100%; } }

/* Header */
.tracker-header {
  position: relative; z-index: 1; display: flex; align-items: center; gap: 10px;
}
.tracker-avatar {
  width: 44px; height: 44px; flex-shrink: 0;
  filter: drop-shadow(0 0 8px rgba(255,215,0,0.6));
  border-radius: 50%; object-fit: cover;
}
.tracker-title {
  font-size: 22px; font-weight: 800; color: #FFD700;
  text-shadow: 0 1px 4px rgba(0,0,0,0.5);
}

/* ETA Countdown */
.tracker-eta {
  position: relative; z-index: 1;
  display: flex; align-items: center; gap: 12px;
  padding: 12px 16px; background: rgba(255,255,255,0.06); border-radius: 14px;
  border: 1px solid rgba(255,215,0,0.2);
}
.tracker-eta-icon { font-size: 1.8rem; }
.tracker-eta-text { display: flex; flex-direction: column; }
.tracker-eta-label { font-size: 0.7rem; opacity: 0.6; }
.tracker-eta-countdown {
  font-size: 1.4rem; font-weight: 800; color: #FFD700;
  font-variant-numeric: tabular-nums;
  text-shadow: 0 0 12px rgba(255,215,0,0.4);
}

/* Progress bar (red sleigh) */
.tracker-progress { position: relative; z-index: 1; }
.tracker-track {
  position: relative; height: 14px;
  background: rgba(255,255,255,0.12); border-radius: 7px;
  overflow: visible;
}
.tracker-fill {
  height: 100%; border-radius: 7px;
  background: linear-gradient(90deg, #ff4d4d, #ffd93d, #6bd968);
  transition: width 0.8s ease;
  box-shadow: 0 0 12px rgba(255,100,100,0.6);
}
.tracker-sleigh-red {
  position: absolute; top: -14px; font-size: 1.6rem;
  transform: translateX(-50%);
  transition: left 0.8s ease;
  filter: drop-shadow(0 0 6px rgba(255,77,77,0.9)) hue-rotate(0deg) sepia(1) saturate(5) hue-rotate(-10deg);
}
.tracker-pct { text-align: right; font-size: 0.8rem; opacity: 0.8; margin-top: 6px; }

/* Distance bar (green sleigh, house at end) */
.tracker-distance { position: relative; z-index: 1; }
.tracker-fill-green {
  height: 100%; border-radius: 7px;
  background: linear-gradient(90deg, #2e7d32, #6bd968);
  transition: width 0.8s ease;
  box-shadow: 0 0 12px rgba(107,217,104,0.6);
}
.tracker-sleigh-green {
  position: absolute; top: -14px; font-size: 1.6rem;
  transform: translateX(-50%);
  transition: left 0.8s ease;
  filter: drop-shadow(0 0 6px rgba(107,217,104,0.9)) sepia(1) saturate(3) hue-rotate(60deg);
}
.tracker-house {
  position: absolute; right: -4px; top: -16px; font-size: 1.8rem;
  filter: drop-shadow(0 0 6px rgba(255,215,0,0.6));
}

/* Presents counter + fill icon */
.tracker-counter {
  position: relative; z-index: 1;
  display: flex; align-items: center; gap: 14px;
  padding: 16px; background: rgba(255,255,255,0.06); border-radius: 16px;
  border: 1px solid rgba(255,215,0,0.15);
}
.tracker-counter.pulse { animation: bounce 0.6s; }
@keyframes bounce {
  0%,100% { transform: scale(1); }
  30% { transform: scale(1.08); }
  60% { transform: scale(0.97); }
}
.tracker-gift-fill {
  width: 50px; height: 50px; flex-shrink: 0;
  position: relative;
}
.tracker-gift-svg {
  width: 100%; height: 100%;
  filter: drop-shadow(0 2px 6px rgba(0,0,0,0.3));
}
.tracker-counter-text { display: flex; flex-direction: column; }
.tracker-number {
  font-size: 1.8rem; font-weight: 800; line-height: 1;
  background: linear-gradient(90deg, #ffd93d, #ff6b6b);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.tracker-label { font-size: 0.8rem; opacity: 0.7; margin-top: 4px; }
.tracker-label-small { font-size: 0.65rem; opacity: 0.5; margin-top: 2px; }

/* Stops */
.tracker-stops {
  position: relative; z-index: 1; display: flex; gap: 10px; align-items: stretch;
}
.tracker-stop {
  flex: 1; background: rgba(255,255,255,0.06); border-radius: 14px;
  padding: 10px 12px; border-left: 3px solid rgba(255,255,255,0.3);
}
.tracker-stop-next { border-left-color: #6bd968; }
.tracker-stop-tag {
  font-size: 0.6rem; letter-spacing: 0.1em; opacity: 0.6;
  margin-bottom: 4px; font-weight: 600;
}
.tracker-stop-city { font-size: 0.95rem; font-weight: 600; line-height: 1.2; }
.tracker-arrow {
  display: flex; align-items: center; font-size: 1.3rem;
  color: #ffd93d; filter: drop-shadow(0 0 4px rgba(255,217,61,0.6));
}

/* Gauges */
.tracker-gauges {
  position: relative; z-index: 1; display: flex; gap: 12px;
}
.tracker-gauge {
  flex: 1; background: rgba(255,255,255,0.06); border-radius: 14px;
  padding: 12px; text-align: center;
  border: 1px solid rgba(255,215,0,0.1);
}
.tracker-gauge-label {
  font-size: 0.6rem; letter-spacing: 0.1em; opacity: 0.6;
  font-weight: 600; margin-bottom: 8px;
}
.tracker-gauge-value-big {
  font-size: 1.6rem; font-weight: 800; color: #ffd93d; line-height: 1;
}
.tracker-gauge-unit { font-size: 0.7rem; opacity: 0.6; }

/* Stats grid */
.tracker-stats {
  position: relative; z-index: 1;
  display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px;
}
.tracker-stat {
  background: rgba(255,255,255,0.04); border-radius: 10px;
  padding: 8px 6px; display: flex; align-items: center; gap: 6px;
  border: 1px solid rgba(255,215,0,0.08);
}
.tracker-stat-icon { font-size: 1.2rem; flex-shrink: 0; }
.tracker-stat-text { display: flex; flex-direction: column; min-width: 0; }
.tracker-stat-value {
  font-size: 0.85rem; font-weight: 700; color: #fff; line-height: 1.1;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.tracker-stat-label { font-size: 0.6rem; opacity: 0.5; }

/* Empty state */
.tracker-empty {
  position: relative; z-index: 1; text-align: center; padding: 40px 20px;
}
.tracker-empty-icon { font-size: 3rem; margin-bottom: 12px; }
.tracker-empty p { opacity: 0.7; margin-bottom: 6px; }
.tracker-empty-hint { font-size: 0.75rem; opacity: 0.5; }

/* Responsive */
@media (max-width: 380px) {
  .tracker-stats { grid-template-columns: repeat(2, 1fr); }
  .tracker-gauges { flex-direction: column; }
}
    `;
  }
}

customElements.define('santa-tracker-card', SantaTrackerCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: 'santa-tracker-card',
  name: 'Santa Tracker Card',
  description: 'Animated sleigh progress, presents counter, ETA countdown, distance bar, speed gauge, and fun stats',
  preview: true,
});
