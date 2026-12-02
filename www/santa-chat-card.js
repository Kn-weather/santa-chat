/**
 * Santa Chat Card v3.2
 * Routes messages through the santa_chat integration's send_message service
 * (via callWS with return_response), which handles conversation, wish list
 * context, error tracking, and chat history. Reads config from the
 * integration sensor entity.
 *
 * TTS: Two independent speaker buttons (browser + media player), each
 * red when off / green when on (Christmas colors), with tooltips.
 *
 * The chat-card class architecture (HTMLElement subclass with _messages /
 * _busy / _conversationId / _built instance fields and the
 * build -> renderMessages -> setBusy -> send method flow) was originally
 * inspired by Thyraz's assist-chat-card:
 *   https://github.com/Thyraz/assist-chat-display
 * All visual design, integration binding, TTS, quick prompts, visual editor,
 * and service-based messaging are original work for this integration.
 */

function santaChatFallbackConfig() {
  return {
    title: 'Chat with Santa',
    santa_avatar_url: '',
    subtitle: 'Direct line to the North Pole',
    quick_prompts: [],
    background_image: '',
    tts_browser: true,
    tts_service: '',
    tts_entity: '',
    tts_media_player: '',
    kid_name: '',
    auto_welcome: true,
    agent_id: '',
  };
}

class SantaChatCardEditor extends HTMLElement {
  constructor() {
    super();
    this._config = { entity: '' };
    this._hass = null;
  }
  setConfig(config) {
    this._config = { entity: '', ...config };
    this._render();
  }
  set hass(hass) {
    this._hass = hass;
    this.querySelectorAll('ha-entity-picker').forEach((p) => { p.hass = hass; });
  }
  _fireChanged() {
    this.dispatchEvent(new CustomEvent('config-changed', { detail: { config: this._config } }));
  }
  _render() {
    this.innerHTML = '';
    const root = document.createElement('div');
    root.style.padding = '16px';
    const h3 = document.createElement('h3');
    h3.textContent = 'Santa Chat Sensor';
    h3.style.cssText = 'font-size:14px;font-weight:600;color:var(--primary-text-color);border-bottom:1px solid var(--divider-color);padding-bottom:4px;margin:0 0 8px 0';
    root.appendChild(h3);
    const help = document.createElement('p');
    help.style.cssText = 'font-size:12px;color:var(--secondary-text-color);margin:0 0 12px 0';
    help.textContent = 'Select the Santa Chat sensor entity. All settings are managed in Settings → Devices & services → Santa Chat → Configure.';
    root.appendChild(help);
    const wrap = document.createElement('div');
    wrap.style.cssText = 'display:flex;flex-direction:column;gap:4px';
    const label = document.createElement('label');
    label.style.cssText = 'font-size:12px;color:var(--secondary-text-color)';
    label.textContent = 'Santa Chat Entity';
    wrap.appendChild(label);
    const picker = document.createElement('ha-entity-picker');
    picker.hass = this._hass;
    picker.value = this._config.entity || '';
    picker.setAttribute('include-domains', 'sensor');
    picker.addEventListener('value-changed', (ev) => {
      this._config = { ...this._config, entity: ev.detail.value };
      this._fireChanged();
    });
    wrap.appendChild(picker);
    root.appendChild(wrap);
    this.appendChild(root);
  }
}

class SantaChatCard extends HTMLElement {
  constructor() {
    super();
    this._hass = null;
    this._config = { entity: '' };
    this._messages = [];
    this._busy = false;
    this._conversationId = null;
    this._built = false;
    // TTS: two independent toggles (red when off, green when on)
    this._ttsBrowser = true;      // browser TTS on by default
    this._ttsMediaPlayer = false;  // media player TTS off by default
  }

  static getConfigElement() { return document.createElement('santa-chat-card-editor'); }
  static getStubConfig() { return { entity: '' }; }

  setConfig(config) {
    this._config = { entity: '', ...config };
    if (this._built) this._refreshConfig();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) {
      this._build();
    } else {
      this._refreshConfig();
    }
  }

  getCardSize() { return 6; }

  connectedCallback() { if (this._hass && !this._built) this._build(); }
  disconnectedCallback() {
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  }

  // ─── Read config from integration entity ─────────────────
  _getConfig() {
    if (!this._config.entity || !this._hass) return santaChatFallbackConfig();
    const state = this._hass.states[this._config.entity];
    if (!state || !state.attributes) return santaChatFallbackConfig();
    return {
      title: state.attributes.title || 'Chat with Santa',
      subtitle: state.attributes.subtitle || 'Direct line to the North Pole',
      quick_prompts: state.attributes.quick_prompts || [],
      background_image: state.attributes.background_image || '',
      tts_browser: state.attributes.tts_browser !== false,
      tts_service: state.attributes.tts_service || '',
      tts_entity: state.attributes.tts_entity || '',
      tts_media_player: state.attributes.tts_media_player || '',
      kid_name: state.attributes.kid_name || '',
      auto_welcome: state.attributes.auto_welcome !== false,
      agent_id: state.attributes.agent_id || '',
      santa_avatar_url: state.attributes.santa_avatar_url || '',
    };
  }

  _refreshConfig() {
    const cfg = this._getConfig();
    // Update title/subtitle
    const titleEl = this.querySelector('.santa-title');
    if (titleEl) titleEl.textContent = cfg.title;
    const subEl = this.querySelector('.santa-status');
    if (subEl && !this._busy) subEl.textContent = cfg.subtitle;
    // Update background
    const root = this.querySelector('.santa-root');
    if (root && cfg.background_image) {
      root.style.backgroundImage = `linear-gradient(165deg, rgba(139,0,0,0.85), rgba(107,0,0,0.85)), url('${cfg.background_image}')`;
      root.style.backgroundSize = 'cover';
      root.style.backgroundPosition = 'center';
    }
    // Update quick prompts — only if section exists and there are prompts
    const promptsEl = this.querySelector('.santa-quick-prompts');
    if (promptsEl && cfg.quick_prompts && cfg.quick_prompts.length > 0) {
      promptsEl.innerHTML = cfg.quick_prompts
        .map((p, i) => `<button type="button" class="santa-prompt-btn" data-i="${i}">${this._esc(p.label)}</button>`)
        .join('');
      this._attachPromptListeners();
    }
  }

  // ─── Build the card DOM (once) ────────────────────────────
  _build() {
    this._built = true;
    const cfg = this._getConfig();

    this.innerHTML = `<style>${this._styles()}</style>
      <div class="santa-root"${cfg.background_image ? ` style="background-image:linear-gradient(165deg,rgba(139,0,0,0.85),rgba(107,0,0,0.85)),url('${this._esc(cfg.background_image)}');background-size:cover;background-position:center"` : ''}>
        <div class="santa-snow"></div>
        <div class="santa-header">
          <img src="${this._esc(cfg.santa_avatar_url || '/local/santa.png')}" class="santa-avatar santa-avatar-idle" id="santa-avatar" alt="Santa" />
          <div class="santa-header-text">
            <div class="santa-title">${this._esc(cfg.title)}</div>
            <div class="santa-status" id="santa-status">${this._esc(cfg.subtitle)}</div>
          </div>
          <div class="santa-tts-buttons">
            <button type="button" class="santa-tts-btn tts-off" id="santa-tts-browser" title="Browser TTS: Off">💻</button>
            <button type="button" class="santa-tts-btn tts-off" id="santa-tts-media" title="Media Player TTS: Off">🔊</button>
          </div>
        </div>
        <div class="santa-chat-area" id="santa-chat"></div>
        ${(cfg.quick_prompts && cfg.quick_prompts.length > 0) ? `<div class="santa-quick-prompts" id="santa-prompts">
          ${cfg.quick_prompts.map((p, i) => `<button type="button" class="santa-prompt-btn" data-i="${i}">${this._esc(p.label)}</button>`).join('')}
        </div>` : ''}
        <div class="santa-input-row">
          <input type="text" id="santa-input" placeholder="Type your message to Santa..." autocomplete="off" />
          <button type="button" id="santa-send" class="santa-send-btn">Send</button>
        </div>
      </div>`;

    // Listeners
    this.querySelector('#santa-send').addEventListener('click', () => this._send());
    const input = this.querySelector('#santa-input');
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); this._send(); }
    });
    this._attachPromptListeners();

    // TTS buttons — two independent toggles (browser + media player)
    this.querySelector('#santa-tts-browser').addEventListener('click', () => {
      this._ttsBrowser = !this._ttsBrowser;
      this._updateTtsButtons();
    });
    this.querySelector('#santa-tts-media').addEventListener('click', () => {
      const cfg = this._getConfig();
      if (!cfg.tts_service) return; // can't toggle if no media player configured
      this._ttsMediaPlayer = !this._ttsMediaPlayer;
      this._updateTtsButtons();
    });
    this._updateTtsButtons();

    // Welcome message
    if (cfg.auto_welcome && this._messages.length === 0) {
      const kid = cfg.kid_name;
      this._messages.push({
        role: 'santa',
        text: kid
          ? `Ho ho ho! Hello ${kid}! Welcome to the North Pole! What would you like to ask Santa today?`
          : "Ho ho ho! Welcome to the North Pole! What would you like to ask Santa today?",
      });
    }
    this._renderMessages();
  }

  _attachPromptListeners() {
    this.querySelectorAll('.santa-prompt-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const cfg = this._getConfig();
        const i = parseInt(btn.dataset.i, 10);
        const p = cfg.quick_prompts[i];
        if (p && p.text) {
          this.querySelector('#santa-input').value = p.text;
          this._send();
        }
      });
    });
  }

  // ─── Send message via integration service (returns reply) ─
  async _send() {
    if (this._busy || !this._hass) return;
    const text = (this.querySelector('#santa-input').value || '').trim();
    if (!text) return;
    this.querySelector('#santa-input').value = '';

    // Add kid message
    this._messages.push({ role: 'kid', text });
    this._renderMessages();
    this._setBusy(true);

    const cfg = this._getConfig();

    // Typing indicator
    this._messages.push({ role: 'santa', text: '', typing: true });
    this._renderMessages();

    try {
      // Call the integration's send_message service via WebSocket
      // This goes through the coordinator: wish list context, conversation,
      // chat history storage, media player TTS — all handled by the integration
      const response = await this._hass.callWS({
        type: 'call_service',
        domain: 'santa_chat',
        service: 'send_message',
        service_data: { message: text },
        return_response: true,
      });

      const speech = response?.response?.reply || response?.reply || 'Ho ho ho! The elves are working on that!';

      // Replace typing bubble with actual reply
      this._messages[this._messages.length - 1] = { role: 'santa', text: speech };
      this._renderMessages();

      // TTS: each button controls its own speaker independently
      if (this._ttsBrowser) {
        this._speakBrowser(speech);
      }
      if (this._ttsMediaPlayer && cfg.tts_service) {
        this._speakMediaPlayer(speech, cfg);
      }

      // Avatar reaction
      this._avatarState('replying');
      setTimeout(() => this._avatarState('idle'), 2000);

    } catch (err) {
      const errText = err?.message || err?.error || 'Unknown error';
      this._messages[this._messages.length - 1] = {
        role: 'santa',
        text: `Ho ho ho! My workshop communication is having trouble! (${errText})`,
      };
      this._renderMessages();
    }

    this._setBusy(false);
  }

  _setBusy(busy) {
    this._busy = busy;
    const sendBtn = this.querySelector('#santa-send');
    const input = this.querySelector('#santa-input');
    if (sendBtn) sendBtn.disabled = busy;
    if (input) { input.disabled = busy; if (!busy) input.focus(); }
    this._avatarState(busy ? 'thinking' : 'idle');
    const status = this.querySelector('#santa-status');
    if (status) status.textContent = busy ? 'Santa is thinking...' : this._getConfig().subtitle;
  }

  _avatarState(state) {
    const av = this.querySelector('#santa-avatar');
    if (av) av.className = `santa-avatar santa-avatar-${state}`;
  }

  _updateTtsButtons() {
    const cfg = this._getConfig();
    const hasMedia = !!cfg.tts_service;

    const browserBtn = this.querySelector('#santa-tts-browser');
    if (browserBtn) {
      browserBtn.classList.toggle('tts-on', this._ttsBrowser);
      browserBtn.classList.toggle('tts-off', !this._ttsBrowser);
      browserBtn.title = `Browser TTS: ${this._ttsBrowser ? 'On (plays in card)' : 'Off'}`;
    }

    const mediaBtn = this.querySelector('#santa-tts-media');
    if (mediaBtn) {
      mediaBtn.classList.toggle('tts-on', this._ttsMediaPlayer);
      mediaBtn.classList.toggle('tts-off', !this._ttsMediaPlayer);
      mediaBtn.title = hasMedia
        ? `Media Player TTS: ${this._ttsMediaPlayer ? 'On (plays on speaker)' : 'Off'}`
        : 'Media Player TTS: not configured (set TTS service in integration options)';
      mediaBtn.style.opacity = hasMedia ? '1' : '0.3';
      mediaBtn.disabled = !hasMedia;
    }
  }

  // ─── TTS ──────────────────────────────────────────────────
  _speakBrowser(text) {
    if (!window.speechSynthesis) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.rate = 0.9;
    u.pitch = 0.7;
    const voices = window.speechSynthesis.getVoices();
    if (voices.length > 0) {
      const v = voices.find(v => v.name.toLowerCase().includes('male') || v.name.toLowerCase().includes('david') || v.name.toLowerCase().includes('daniel'))
        || voices.find(v => v.lang.startsWith('en'));
      if (v) u.voice = v;
    }
    window.speechSynthesis.speak(u);
  }

  _speakMediaPlayer(text, cfg) {
    if (!cfg.tts_service) return;
    const parts = cfg.tts_service.split('.');
    if (parts.length < 2) return;
    const data = { message: text };
    if (cfg.tts_entity) data.entity_id = cfg.tts_entity;
    if (cfg.tts_media_player) data.media_player_entity_id = cfg.tts_media_player;
    this._hass.callService(parts[0], parts.slice(1).join('.'), data);
  }

  // ─── Render messages ──────────────────────────────────────
  _renderMessages() {
    const area = this.querySelector('#santa-chat');
    if (!area) return;
    area.innerHTML = '';
    const cfg = this._getConfig();
    const hasTTS = cfg.tts_browser || cfg.tts_service;

    for (const m of this._messages) {
      const el = document.createElement('div');
      el.className = `santa-msg santa-msg-${m.role}`;

      if (m.role === 'santa') {
        const text = m.typing ? '<span class="santa-dots"><span></span><span></span><span></span></span>' : this._esc(m.text);
        el.innerHTML = `<img src="${this._esc(this._getConfig().santa_avatar_url || '/local/santa.png')}" class="santa-msg-avatar" alt="Santa" />
          <div class="santa-msg-content">
            <div class="santa-msg-bubble santa-msg-bubble-santa">${text}</div>
            ${hasTTS && !m.typing ? `<button type="button" class="santa-speak-btn" data-t="${this._esc(m.text)}">🔊</button>` : ''}
          </div>`;
      } else {
        el.innerHTML = `<div class="santa-msg-content">
          <div class="santa-msg-bubble santa-msg-bubble-kid">${this._esc(m.text)}</div>
        </div>`;
      }
      area.appendChild(el);
    }

    // Speaker buttons — always play regardless of auto-play toggle
    this.querySelectorAll('.santa-speak-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const cfg = this._getConfig();
        const text = btn.dataset.t;
        // Speaker button always plays via both methods if available
        this._speakBrowser(text);
        if (cfg.tts_service) this._speakMediaPlayer(text, cfg);
      });
    });

    area.scrollTop = area.scrollHeight;
  }

  // ─── Utilities ────────────────────────────────────────────
  _esc(str) {
    if (!str) return '';
    return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#039;');
  }

  _styles() {
    return `
.santa-root {
  font-family: 'Inter', 'Roboto', 'Segoe UI', sans-serif;
  position: relative; overflow: hidden; border-radius: 16px;
  border: 3px solid #FFD700;
  background: linear-gradient(165deg, #8B0000 0%, #a01818 40%, #6B0000 100%);
  box-shadow: 0 8px 32px rgba(0,0,0,0.5), inset 0 0 40px rgba(255,215,0,0.08);
  display: flex; flex-direction: column; height: 520px; max-height: 520px;
}
.santa-snow {
  position: absolute; inset: 0; pointer-events: none; z-index: 1; opacity: 0.6;
  background-image:
    radial-gradient(2px 2px at 20px 30px, rgba(255,255,255,0.8), transparent),
    radial-gradient(2px 2px at 60px 70px, rgba(255,255,255,0.6), transparent),
    radial-gradient(1px 1px at 50px 50px, rgba(255,255,255,0.5), transparent),
    radial-gradient(2px 2px at 130px 80px, rgba(255,255,255,0.7), transparent),
    radial-gradient(1px 1px at 90px 10px, rgba(255,255,255,0.5), transparent),
    radial-gradient(1.5px 1.5px at 170px 40px, rgba(255,255,255,0.6), transparent),
    radial-gradient(2px 2px at 200px 100px, rgba(255,255,255,0.8), transparent),
    radial-gradient(1px 1px at 250px 60px, rgba(255,255,255,0.4), transparent);
  background-size: 300px 200px; animation: santa-snow-fall 15s linear infinite;
}
@keyframes santa-snow-fall { 0% { background-position: 0 0; } 100% { background-position: 0 200px; } }
.santa-header { display: flex; align-items: center; gap: 12px; padding: 14px 16px; z-index: 2; position: relative; }
.santa-avatar { width: 40px; height: 40px; flex-shrink: 0; filter: drop-shadow(0 2px 4px rgba(0,0,0,0.4)); border-radius: 50%; object-fit: cover; }
.santa-avatar-idle { animation: santa-bounce 3s ease-in-out infinite; }
@keyframes santa-bounce { 0%,100% { transform: translateY(0); } 50% { transform: translateY(-4px); } }
.santa-avatar-thinking { animation: santa-think 0.8s ease-in-out infinite; }
@keyframes santa-think { 0%,100% { transform: rotate(-5deg) scale(1); } 50% { transform: rotate(5deg) scale(1.1); } }
.santa-avatar-replying { animation: santa-hoho 0.4s ease-in-out 3; }
@keyframes santa-hoho { 0%,100% { transform: scale(1); } 50% { transform: scale(1.2) rotate(-3deg); } }
.santa-header-text { flex: 1; }
.santa-tts-buttons { display: flex; gap: 6px; flex-shrink: 0; }
.santa-tts-btn {
  border-radius: 10px; padding: 6px 10px; font-size: 16px; cursor: pointer;
  transition: all 0.2s ease; line-height: 1; border: 1px solid rgba(255,215,0,0.4);
}
.santa-tts-btn.tts-on {
  background: #2e7d32; color: #fff; box-shadow: 0 0 8px rgba(46,125,50,0.6);
}
.santa-tts-btn.tts-off {
  background: #c62828; color: rgba(255,255,255,0.8); box-shadow: 0 0 4px rgba(198,40,40,0.4);
}
.santa-tts-btn:hover:not(:disabled) { transform: scale(1.15); }
.santa-tts-btn:disabled { cursor: not-allowed; }
.santa-title { font-size: 20px; font-weight: 800; color: #FFD700; text-shadow: 0 1px 3px rgba(0,0,0,0.5); }
.santa-status { font-size: 12px; color: rgba(255,255,255,0.7); margin-top: 2px; }
.santa-chat-area { flex: 1; overflow-y: auto; padding: 12px 16px; z-index: 2; position: relative; display: flex; flex-direction: column; gap: 10px; }
.santa-chat-area::-webkit-scrollbar { width: 6px; }
.santa-chat-area::-webkit-scrollbar-thumb { background: rgba(255,215,0,0.3); border-radius: 3px; }
.santa-msg { display: flex; gap: 8px; align-items: flex-start; animation: santa-msg-in 0.3s ease; }
@keyframes santa-msg-in { 0% { opacity: 0; transform: translateY(10px); } 100% { opacity: 1; transform: translateY(0); } }
.santa-msg-santa { justify-content: flex-start; }
.santa-msg-kid { justify-content: flex-end; }
.santa-msg-avatar { width: 28px; height: 28px; flex-shrink: 0; margin-top: 2px; border-radius: 50%; object-fit: cover; }
.santa-msg-content { display: flex; flex-direction: column; gap: 4px; max-width: 80%; }
.santa-msg-kid .santa-msg-content { align-items: flex-end; }
.santa-msg-bubble { padding: 10px 14px; border-radius: 14px; font-size: 15px; line-height: 1.5; word-wrap: break-word; }
.santa-msg-bubble-santa { background: linear-gradient(135deg, #fff8e1, #ffecb3); color: #4a1500; border: 2px solid #FFD700; border-top-left-radius: 4px; }
.santa-msg-bubble-kid { background: linear-gradient(135deg, #2e7d32, #1b5e20); color: #fff; border-top-right-radius: 4px; }
.santa-speak-btn { align-self: flex-start; background: rgba(255,255,255,0.15); border: 1px solid rgba(255,215,0,0.4); border-radius: 12px; padding: 3px 8px; font-size: 14px; cursor: pointer; color: #FFD700; }
.santa-speak-btn:hover { background: rgba(255,215,0,0.2); transform: scale(1.1); }
.santa-dots { display: inline-flex; gap: 4px; padding: 4px 0; }
.santa-dots span { width: 8px; height: 8px; background: #b8860b; border-radius: 50%; animation: santa-dot 1.4s infinite; }
.santa-dots span:nth-child(2) { animation-delay: 0.2s; }
.santa-dots span:nth-child(3) { animation-delay: 0.4s; }
@keyframes santa-dot { 0%,60%,100% { opacity: 0.3; transform: scale(0.8); } 30% { opacity: 1; transform: scale(1.2); } }
.santa-quick-prompts { display: flex; gap: 6px; padding: 8px 12px; overflow-x: auto; z-index: 2; position: relative; }
.santa-quick-prompts::-webkit-scrollbar { display: none; }
.santa-prompt-btn { flex-shrink: 0; padding: 6px 12px; border-radius: 20px; background: linear-gradient(135deg, #c62828, #b71c1c); border: 1px solid #FFD700; color: #fff; font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap; font-family: inherit; }
.santa-prompt-btn:hover { transform: scale(1.05); box-shadow: 0 2px 8px rgba(255,215,0,0.3); }
.santa-input-row { display: flex; gap: 8px; padding: 10px 12px 14px; z-index: 2; position: relative; }
.santa-input-row input { flex: 1; padding: 10px 14px; border-radius: 22px; border: 2px solid rgba(255,215,0,0.3); background: rgba(255,255,255,0.95); color: #333; font-size: 15px; font-family: inherit; outline: none; }
.santa-input-row input:focus { border-color: #FFD700; }
.santa-send-btn { padding: 10px 20px; border-radius: 22px; border: none; background: linear-gradient(135deg, #FFD700, #FFA000); color: #4a1500; font-size: 15px; font-weight: 700; cursor: pointer; flex-shrink: 0; font-family: inherit; }
.santa-send-btn:hover { transform: scale(1.05); }
.santa-send-btn:disabled { opacity: 0.5; }
    `;
  }
}

customElements.define('santa-chat-card-editor', SantaChatCardEditor);
customElements.define('santa-chat-card', SantaChatCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: 'santa-chat-card',
  name: 'Santa Chat Card',
  description: 'Festive chat for kids to talk to Santa — direct WebSocket, browser TTS, reads config from integration',
  preview: true,
});
