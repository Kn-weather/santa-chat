/**
 * Santa Tracker Card v1.0
 * A festive command-center card showing Santa's live flight data:
 * animated sleigh progress bar, presents counter, speed gauge, altitude,
 * last/next destinations, and fun stats (cookies, mince pies, carrots, etc.)
 *
 * Reads from sensors using a configurable prefix (default: 'santa'):
 *   sensor.{prefix}_tracker_data       — JSON with l/n/a/o/p/li/ni
 *   sensor.{prefix}_last_destination   — last city name
 *   sensor.{prefix}_next_destination   — next city name
 *   sensor.{prefix}_sleigh_speed_live  — speed in mph
 *   sensor.{prefix}_altitude_live      — altitude in feet
 *   sensor.{prefix}_journey_complete_live — % complete
 *   sensor.{prefix}_presents_delivered — presents count
 *   sensor.{prefix}_presents_delivered_live — presents count (live)
 *   sensor.{prefix}_cookies_eaten_live — cookies
 *   sensor.{prefix}_mince_pies_eaten_live — mince pies
 *   sensor.{prefix}_carrots_eaten_live — carrots
 *   sensor.{prefix}_milk_drunk_live    — milk in liters
 *   sensor.{prefix}_ho_ho_hos_live     — ho-ho-hos count
 *   sensor.{prefix}_homes_visited_live — homes visited
 *
 * Config:
 *   type: custom:santa-tracker-card
 *   prefix: santa          # optional, default 'santa'
 *   title: Santa Tracker   # optional, default 'Santa Tracker'
 */

class SantaTrackerCard extends HTMLElement {
  constructor() {
    super();
    this._hass = null;
    this._config = {};
    this._built = false;
    this._prevPresents = null;
    this._prevSpeed = null;
    // Pre-generate snowflakes (static positions, animated via CSS)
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
      ...config,
    };
    if (this._built) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    else this._render();
  }

  getCardSize() { return 8; }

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

    // Supplement with individual sensors
    if (!data.lastCity) data.lastCity = this._read('last_destination') || '';
    if (!data.nextCity) data.nextCity = this._read('next_destination') || '';
    if (data.presents === null || data.presents === undefined) {
      data.presents = this._readInt('presents_delivered') ?? this._readInt('presents_delivered_live');
    }
    data.speed = this._readInt('sleigh_speed_live');
    data.altitude = this._readInt('altitude_live');
    data.journeyPct = this._readFloat('journey_complete_live');
    data.cookies = this._readInt('cookies_eaten_live');
    data.mincePies = this._readInt('mince_pies_eaten_live');
    data.carrots = this._readInt('carrots_eaten_live');
    data.milk = this._readFloat('milk_drunk_live');
    data.hoHoHos = this._readInt('ho_ho_hos_live');
    data.homes = this._readInt('homes_visited_live');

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
    const hasData = d.lastCity || d.presents !== null || d.journeyPct !== null;

    if (!hasData) {
      root.innerHTML = `
        <div class="tracker-snow">${this._flakes.map(f => `<span class="flake" style="left:${f.left}%;width:${f.size}px;height:${f.size}px;opacity:${f.opacity};animation-duration:${f.duration}s;animation-delay:-${f.delay}s;"></span>`).join('')}</div>
        <div class="tracker-header">
          <div class="tracker-icon">🛷</div>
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

    const pct = d.journeyPct ?? 0;
    const presents = d.presents ?? 0;
    const speed = d.speed ?? 0;
    const altitude = d.altitude ?? 0;

    // Detect presents change for pulse animation
    let pulseClass = '';
    if (this._prevPresents !== null && presents !== this._prevPresents) {
      pulseClass = ' pulse';
    }
    this._prevPresents = presents;

    // Speed gauge angle (0-10000 mph maps to 0-180 degrees)
    const speedAngle = Math.min(180, (speed / 10000) * 180);

    root.innerHTML = `
      <div class="tracker-snow">${this._flakes.map(f => `<span class="flake" style="left:${f.left}%;width:${f.size}px;height:${f.size}px;opacity:${f.opacity};animation-duration:${f.duration}s;animation-delay:-${f.delay}s;"></span>`).join('')}</div>

      <div class="tracker-header">
        <div class="tracker-icon">🛷</div>
        <div class="tracker-title">${this._esc(this._config.title)}</div>
      </div>

      <div class="tracker-progress">
        <div class="tracker-track">
          <div class="tracker-fill" style="width:${pct}%"></div>
          <div class="tracker-sleigh" style="left:${Math.min(97, Math.max(3, pct))}%">🛷</div>
        </div>
        <div class="tracker-pct">${this._fmtPct(pct)}% complete</div>
      </div>

      <div class="tracker-counter${pulseClass}">
        <span class="tracker-gift">🎁</span>
        <div class="tracker-counter-text">
          <span class="tracker-number">${this._fmt(presents)}</span>
          <span class="tracker-label">presents delivered</span>
        </div>
      </div>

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

      <div class="tracker-gauges">
        <div class="tracker-gauge">
          <div class="tracker-gauge-label">SPEED</div>
          <div class="tracker-gauge-visual">
            <div class="tracker-gauge-arc" style="--angle:${speedAngle}deg;"></div>
            <div class="tracker-gauge-value">${this._fmt(speed)}</div>
            <div class="tracker-gauge-unit">mph</div>
          </div>
        </div>
        <div class="tracker-gauge tracker-gauge-alt">
          <div class="tracker-gauge-label">ALTITUDE</div>
          <div class="tracker-gauge-value-big">${this._fmt(altitude)}</div>
          <div class="tracker-gauge-unit">feet</div>
        </div>
      </div>

      <div class="tracker-stats">
        ${this._statCard('🍪', d.cookies, 'cookies')}
        ${this._statCard('🥧', d.mincePies, 'mince pies')}
        ${this._statCard('🥕', d.carrots, 'carrots')}
        ${this._statCard('🥛', d.milk !== null ? d.milk.toFixed(1) : null, 'liters milk')}
        ${this._statCard('🎅', d.hoHoHos, 'ho-ho-hos')}
        ${this._statCard('🏠', d.homes, 'homes visited')}
      </div>
    `;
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
  min-height: 520px; color: #fff;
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
.tracker-icon { font-size: 28px; filter: drop-shadow(0 0 8px rgba(255,215,0,0.6)); }
.tracker-title {
  font-size: 22px; font-weight: 800; color: #FFD700;
  text-shadow: 0 1px 4px rgba(0,0,0,0.5);
}

/* Progress bar */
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
.tracker-sleigh {
  position: absolute; top: -14px; font-size: 1.6rem;
  transform: translateX(-50%);
  transition: left 0.8s ease;
  filter: drop-shadow(0 0 6px rgba(255,200,100,0.9));
}
.tracker-pct { text-align: right; font-size: 0.8rem; opacity: 0.8; margin-top: 6px; }

/* Presents counter */
.tracker-counter {
  position: relative; z-index: 1;
  display: flex; align-items: center; justify-content: center; gap: 12px;
  padding: 16px; background: rgba(255,255,255,0.06); border-radius: 16px;
  border: 1px solid rgba(255,215,0,0.15);
}
.tracker-counter.pulse { animation: bounce 0.6s; }
@keyframes bounce {
  0%,100% { transform: scale(1); }
  30% { transform: scale(1.08); }
  60% { transform: scale(0.97); }
}
.tracker-gift { font-size: 2rem; }
.tracker-counter-text { display: flex; flex-direction: column; align-items: flex-start; }
.tracker-number {
  font-size: 2rem; font-weight: 800; line-height: 1;
  background: linear-gradient(90deg, #ffd93d, #ff6b6b);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.tracker-label { font-size: 0.8rem; opacity: 0.7; margin-top: 4px; }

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
.tracker-gauge-visual {
  position: relative; width: 100px; height: 56px; margin: 0 auto;
  overflow: hidden;
}
.tracker-gauge-arc {
  width: 100px; height: 100px; border-radius: 50%;
  border: 8px solid rgba(255,255,255,0.1);
  border-top-color: #ff4d4d;
  border-right-color: #ffd93d;
  border-bottom-color: transparent;
  border-left-color: transparent;
  transform: rotate(-90deg) rotate(var(--angle, 0deg));
  transition: transform 0.8s ease;
  position: absolute; top: 0; left: 0;
}
.tracker-gauge-value {
  position: absolute; bottom: 0; left: 0; right: 0;
  font-size: 1.2rem; font-weight: 700; color: #ffd93d;
}
.tracker-gauge-unit { font-size: 0.7rem; opacity: 0.6; }
.tracker-gauge-alt { display: flex; flex-direction: column; justify-content: center; }
.tracker-gauge-value-big {
  font-size: 1.6rem; font-weight: 800; color: #ffd93d; line-height: 1;
}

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
  description: 'Animated sleigh progress, presents counter, speed gauge, and fun stats for kids',
  preview: true,
});
