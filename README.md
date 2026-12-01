# Santa Chat — Home Assistant Integration

A magical Christmas integration that lets kids chat with Santa Claus through Home Assistant's conversation agents.

## Features

- **Full integration** with config flow — kid name, Santa prompt, quick prompts, wish list, TTS, background image
- **Christmas wish list** — links to a HA Todo list entity; Santa knows what's on the list
- **Kid-friendly error handling** — when the LLM has errors (503, rate limits), Santa says he's getting a cookie
- **TTS toggle on card** — cycle through Off / Browser / Media Player / Both
- **Browser TTS** — plays directly in the card via Web Speech API (no media player needed)
- **Media player TTS** — plays on configured speaker via HA TTS service
- **North Pole styling** — red background, golden border, animated snow, Santa avatar with reactions
- **Quick prompt buttons** — pre-set questions kids can tap
- **Services** — `santa_chat.send_message`, `santa_chat.add_wish`, `santa_chat.clear_chat`

## Installation

### Via HACS

1. Add this repo as a custom repository in HACS -> Integrations
2. Download "Santa Chat"
3. Copy `www/santa-chat-card.js` to your `/config/www/` folder
4. Add as a Lovelace resource: `/local/santa-chat-card.js?v=1`
5. Restart Home Assistant

### Manual

1. Copy `custom_components/santa_chat/` to `/config/custom_components/`
2. Copy `www/santa-chat-card.js` to `/config/www/`
3. Add the Lovelace resource
4. Restart Home Assistant

## Setup

1. Create a Santa conversation agent in Settings -> Voice assistants
2. Add the Santa Chat integration (Settings -> Devices & services -> Add Integration)
3. Add the Santa Chat Card to a dashboard (pick the sensor entity)

## Card YAML

```yaml
type: custom:santa-chat-card
entity: sensor.santa_chat_kid_name
```

All other settings are managed by the integration.
