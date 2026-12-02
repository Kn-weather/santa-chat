# Santa Chat — Home Assistant Integration + Card

![Santa Chat Card — example conversation](images/santa-chat-card-example.png)

A magical Christmas integration that lets kids chat with Santa Claus through
Home Assistant's conversation agents. The integration houses all the config
(kid name, Santa prompt, quick prompts, wish list, background image, TTS), and
the card reads everything from the integration — no YAML card config needed
beyond picking the entity.

> **Version 1.1.0** — adds the Santa Error sensor, Kid Question sensor,
> automatic wish detection, and a richer wish-list context. See
> [Version History](#version-history) for the full changelog.

## Features

### Chat with Santa

- **Full integration** — config flow with multi-step setup, options flow to
  edit settings anytime, sensor entity exposing all config as attributes
- **Kid name + pronouns** — Santa knows who he's talking to and uses their name
- **Santa system prompt** — fully customizable, stored in the integration
- **Quick prompt buttons** — pre-set questions kids can tap (editable in
  settings)
- **Background image** — set a custom North Pole / Santa scene as the card
  background, configured in the integration settings
- **TTS support** — Santa can speak his replies. A TTS toggle on the card
  cycles through **Off / Browser / Media Player / Both**.
  - **Browser TTS** — plays directly in the card via the Web Speech API
    (no media player needed)
  - **Media player TTS** — plays on a configured speaker via a HA TTS service
- **North Pole Workshop styling** — deep red background, golden border,
  animated falling snow, Santa avatar with reactions (bounce, thinking wobble,
  ho-ho-ho shake)
- **Chat bubbles** — kid messages on right (green), Santa on left (gold/cream)
- **Typing indicator** — animated dots while Santa is "thinking"
- **Auto-play toggle** — toggle Santa's spoken replies on or off from the card

### Christmas Wish List

- **Links to a HA Todo list entity** — Santa knows what's on the list and can
  reference it in conversation
- **Automatic wish detection** — when a kid message contains a wish phrase
  ("I want a bike", "I'd love a puppy", "add a Lego set to my list", etc.), the
  integration extracts the wish and adds it to the linked Todo list
  automatically. Detection uses 10+ regex patterns covering common kid
  phrasings.
- **`wish_list_count` attribute** — the main sensor exposes the current wish
  list size as an attribute, so you can show it on other cards or trigger
  automations
- **Manual add** — kids or parents can also add wishes via the
  `santa_chat.add_wish` service

### Sensors

The integration creates **three** sensor entities, all grouped under the same
device in HA so they appear together in the device panel:

| Entity | Purpose |
|--------|---------|
| `sensor.santa_chat_<kid>` | **Main sensor.** State = the kid's name. Attributes expose the latest Santa reply, full chat history, wish list, wish list count, kid name, card title/subtitle, background image, TTS config, and quick prompts. The card reads from this entity. |
| `sensor.santa_chat_<kid>_errors` | **Error sensor.** State = the most recent error message (or `ok` when the last call succeeded). Attributes expose a rolling error history with timestamps, error type, raw message, and parent-facing troubleshooting notes. Useful for automations that notify you when Santa's LLM is having issues. |
| `sensor.santa_chat_<kid>_kid_questions` | **Question tracker.** State = total number of questions the kid has asked. Attributes expose the recent question history. Use this to see what your kid has been curious about. |

> Replace `<kid>` with your kid's name lowercased and spaces replaced with
> underscores — e.g. `sensor.santa_chat_johnny`.

### Kid-friendly error handling

When the LLM has an error (503 service unavailable, rate limit, timeout,
network error, etc.), the integration:

1. Detects the error type from a list of 17 known patterns
2. Returns one of 6 randomized kid-friendly "Santa is busy" messages instead
   of the raw error — e.g. *"Santa is feeding the reindeer right now — try
   again in a moment!"*
3. Records the full error on the **error sensor** so a parent can see what
   actually happened and how to fix it
4. Skips speaking the error via TTS

### Services

| Service | Description |
|---------|-------------|
| `santa_chat.send_message` | Send a message to Santa and get a reply. **Returns a response** (use `return_response: true` in a `call_service` WebSocket call, or call from a script and read `response`). |
| `santa_chat.add_wish` | Add an item to the child's wish list (writes to the linked Todo entity). |
| `santa_chat.clear_chat` | Clear the chat history stored on the sensor. |

### Example service calls

```yaml
# Send a message to Santa
service: santa_chat.send_message
data:
  message: "Am I on the nice list?"

# Add a wish to the list
service: santa_chat.add_wish
data:
  wish: "Lego Star Wars set"

# Clear chat history
service: santa_chat.clear_chat
```

To call `send_message` from a script and read the reply, use the WebSocket
API directly:

```javascript
const result = await hass.callWS({
  type: "call_service",
  domain: "santa_chat",
  service: "send_message",
  service_data: { message: "Hi Santa!" },
  return_response: true,
});
const reply = result.response.santa_chat.send_message.reply;
```

## Architecture

```
santa-chat/
├── hacs.json                              # HACS metadata (integration type)
├── README.md                              # This file (rendered by HACS)
├── images/
│   └── santa-chat-card-example.png        # Example card screenshot
├── custom_components/
│   └── santa_chat/
│       ├── __init__.py                    # Coordinator + services + conversation logic
│       ├── config_flow.py                 # Multi-step setup + options flow
│       ├── const.py                       # All constants and defaults
│       ├── manifest.json                  # Integration manifest (version 1.1.0)
│       ├── sensor.py                      # Main + error + question sensor entities
│       ├── services.yaml                  # Service schemas and descriptions
│       └── strings.json                   # UI strings for config flow
└── www/
    └── santa-chat-card.js                 # The dashboard card (reads from sensor entity)
```

## Installation

### Via HACS (recommended)

1. In HACS, go to **Integrations → ⋮ → Custom repositories**
2. Add this repo URL: `https://github.com/Kn-weather/santa-chat`
   - Category: **Integration**
3. Click **Download** on "Santa Chat"
4. Copy `www/santa-chat-card.js` to your `/config/www/` folder
   (or use the HACS-installed copy if you've enabled frontend resources via HACS)
5. Add as a Lovelace resource (if not added automatically):
   - URL: `/local/santa-chat-card.js?v=1.1.0`
   - Type: **JavaScript module**
6. Restart Home Assistant

### Manual

1. Copy the `custom_components/santa_chat/` folder to your
   `/config/custom_components/` folder
2. Copy `www/santa-chat-card.js` to `/config/www/`
3. Add the Lovelace resource (above)
4. Restart Home Assistant

## Setup

### Step 1: Create a Santa Conversation Agent

1. Add an LLM integration in **Settings → Devices & services**:
   - Google Generative AI (Gemini), OpenAI Conversation, or Ollama
2. In the integration's Configure menu, paste this **Santa system prompt**:

> You are Santa Claus speaking directly from the North Pole workshop. Keep
> responses cheerful, warm, magical, and concise (2-3 short sentences). Talk
> about reindeer, elves, Mrs. Claus, hot cocoa, and checking the Nice List.
> Never make concrete promises about specific expensive gifts — say you and
> the elves will see what you can do. Keep everything strictly kid-friendly
> and encouraging.

3. **Disable home control** — make sure zero entities are exposed to this
   agent so the kid can't trigger lights/locks.

4. Go to **Settings → Voice assistants → Add assistant**:
   - Name: Santa
   - Conversation agent: select your Santa LLM
   - Note the Agent ID

### Step 2: Add the Santa Chat Integration

1. **Settings → Devices & services → Add Integration → Santa Chat**
2. Multi-step setup:
   - **Kid Setup**: child's name, pronouns, card title/subtitle, optional
     background image URL
   - **Agent**: pick your Santa conversation agent, customize the prompt,
     set max tokens, toggle auto-welcome
   - **Voice & Wish List**: pick TTS service/entity/media player (optional),
     link a Todo list entity for the wish list (optional)

3. After setup, three sensor entities are created:
   `sensor.santa_chat_<kid>`, `sensor.santa_chat_<kid>_errors`, and
   `sensor.santa_chat_<kid>_kid_questions`

### Step 3: Add the Card to a Dashboard

1. Edit dashboard → **Add Card** → **Santa Chat Card**
2. In the visual editor, select the Santa Chat sensor entity
   (`sensor.santa_chat_<kid>`)
3. Done! The card reads all config from the integration.

### Step 4: (Optional) Create a Todo List for the Wish List

1. **Settings → Devices & services → Helpers → Create Helper → Todo list**
2. Name it "Christmas Wish List"
3. In the Santa Chat integration options (Configure), select this todo entity
4. Kids can add wishes via the `santa_chat.add_wish` service, or wishes are
   added automatically when detected in their messages, or you can add items
   directly to the todo list

## How the wish list works

1. The integration reads items from the linked Todo list entity on each
   message (handles both `summary` and `title` keys returned by HA's Todo
   integration)
2. The items are injected into the conversation context — Santa knows what's
   on the list
3. If the kid asks "What's on my wish list?" or "Can you check my list?",
   Santa can reference the items
4. When a kid message contains a detectable wish phrase, the integration
   extracts the wish and calls `todo.add_item` on the linked list — no manual
   action needed
5. Kids or parents can also add items via `santa_chat.add_wish`
6. Santa never promises specific gifts — the system prompt tells him to say
   "the elves will see what they can do"

## Editing Settings

All settings can be edited at any time:

**Settings → Devices & services → Santa Chat → Configure**

This opens the options flow where you can change the kid name, prompt, TTS,
wish list, background image, and all other settings. Changes take effect
immediately.

## Card YAML

The card only needs one config — the entity:

```yaml
type: custom:santa-chat-card
entity: sensor.santa_chat_johnny
```

Everything else is managed by the integration.

## Troubleshooting

| Symptom | Cause / Fix |
|---------|-------------|
| "Santa is busy" message keeps appearing | The LLM is failing. Check the **error sensor** (`sensor.santa_chat_<kid>_errors`) for the real error. Most common: rate limit, invalid API key, or the conversation agent is offline. |
| Wish list shows empty | Make sure you've selected a Todo list entity in the integration options, and that the list actually has items. The integration reads items on each message — send a new message to refresh. |
| Auto-detected wish wasn't added | The kid message didn't match any of the 10+ detection patterns. Use the `santa_chat.add_wish` service to add it manually. |
| Card shows but no replies appear | The card needs HA 2024.1 or newer, and the integration must have a working conversation agent selected. Check the error sensor. |
| Browser TTS doesn't play | Browsers block autoplay with sound. Tap the play button or the TTS toggle once after loading the dashboard — subsequent replies will speak. |
| Media player TTS doesn't play | Verify the TTS service, TTS entity, and media player entity are all set in the integration options, and that the media player is online. |
| Integration doesn't load after update | Delete the `custom_components/santa_chat/__pycache__` folder and restart HA. |

## Version History

| Version | Changes |
|---------|---------|
| **1.1.0** | Added Santa Error sensor (`sensor.santa_chat_<kid>_errors`) with rolling error history and parent troubleshooting notes. Added Kid Question sensor (`sensor.santa_chat_<kid>_kid_questions`) tracking question count and history. Added automatic wish detection with 10+ regex patterns. Added `wish_list_count` attribute on the main sensor. Fixed wish list refresh to read both `summary` and `title` keys. Kid-friendly randomized error messages. |
| **1.0.2** | Initial public release. Config flow, options flow, main sensor, TTS (browser + media player), wish list manual add, North Pole card styling. |

## HACS / Repository Notes

- **Repository type**: Integration
- **HACS manifest**: `hacs.json` in repo root, `content_in_root: false`,
  `domains: ["santa_chat"]`
- **Integration manifest**: `custom_components/santa_chat/manifest.json`
- **Minimum HA version**: 2024.1.0
- **IoT class**: `calculated` (sensors derive state from coordinator updates
  triggered by service calls — no external polling)
- **Dependencies**: none (uses HA's built-in `conversation` and `todo`
  integrations at runtime, but does not declare hard dependencies so the
  integration loads even before those are configured)
- **License**: see repository

## Credits

The chat-card class architecture (HTMLElement subclass with the `_messages` /
`_busy` / `_conversationId` / `_built` instance fields and the
`build → renderMessages → setBusy → send` method flow) was originally inspired
by [Thyraz's assist-chat-card](https://github.com/Thyraz/assist-chat-display).

All visual design (North Pole theme, snow animation, avatar reactions),
integration binding (reading config from the sensor entity), service-based
messaging (routing through `santa_chat.send_message` instead of
`conversation/process` directly), TTS support (browser + media player + toggle),
quick prompts, the visual editor, wish list auto-detection, and the
error/question sensors are original work for this integration.

## License

Provided as-is for personal Home Assistant use.
