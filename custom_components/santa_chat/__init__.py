"""Santa Chat integration."""
from __future__ import annotations

import logging
import random
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CONF_AGENT_ID,
    CONF_AUTO_WELCOME,
    CONF_BACKGROUND_IMAGE,
    CONF_KID_NAME,
    CONF_KID_PRONOUNS,
    CONF_MAX_TOKENS,
    CONF_QUICK_PROMPTS,
    CONF_SANTA_PROMPT,
    CONF_SUBTITLE,
    CONF_TITLE,
    CONF_TODO_LIST_ENTITY,
    CONF_TTS_ENTITY,
    CONF_TTS_MEDIA_PLAYER,
    CONF_TTS_BROWSER,
    CONF_TTS_SERVICE,
    CONF_WISH_LIST_LABEL,
    DEFAULT_QUICK_PROMPTS,
    DEFAULT_SANTA_PROMPT,
    DEFAULT_SUBTITLE,
    DEFAULT_TITLE,
    DEFAULT_WISH_LIST_LABEL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[str] = ["sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Santa Chat from a config entry."""
    coordinator = SantaChatCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Register services — send_message returns the reply as a response
    async def send_message(call: ServiceCall) -> ServiceResponse:
        message = call.data.get("message", "")
        if not message:
            return {"reply": "Ho ho ho! You didn't say anything!"}
        reply = await coordinator.send_message(message)
        return {"reply": reply}

    async def add_wish(call) -> None:
        wish = call.data.get("wish", "")
        if wish:
            await coordinator.add_wish(wish)

    async def clear_chat(call) -> None:
        await coordinator.clear_chat()

    import voluptuous as vol
    hass.services.async_register(
        DOMAIN,
        "send_message",
        send_message,
        schema=vol.Schema({vol.Required("message"): str}),
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(DOMAIN, "add_wish", add_wish)
    hass.services.async_register(DOMAIN, "clear_chat", clear_chat)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        # Remove services if no more entries
        if not hass.data.get(DOMAIN):
            for svc in ["send_message", "add_wish", "clear_chat"]:
                if hass.services.has_service(DOMAIN, svc):
                    hass.services.async_remove(DOMAIN, svc)
    return unload_ok


class SantaChatCoordinator(DataUpdateCoordinator):
    """Coordinator for Santa Chat."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"Santa Chat — {entry.data.get(CONF_KID_NAME, 'Kid')}",
            update_interval=None,
        )
        self.entry = entry
        self._chat_history: list[dict[str, Any]] = []
        self._last_message = ""
        self._last_reply = ""
        self._is_typing = False
        self._wish_list_items: list[str] = []

    @property
    def kid_name(self) -> str:
        return self.entry.data.get(CONF_KID_NAME, "")

    @property
    def agent_id(self) -> str:
        return self.entry.data.get(CONF_AGENT_ID, "")

    async def send_message(self, message: str) -> str:
        """Send a message to Santa."""
        _LOGGER.info("Santa Chat: %s says: %s", self.kid_name, message)

        self._last_message = message
        self._is_typing = True
        self._chat_history.append(
            {"role": "kid", "text": message, "time": datetime.now().isoformat()}
        )
        # Update coordinator data so the sensor picks up the change
        self.async_set_updated_data(self.get_attributes())

        await self._refresh_wish_list()

        try:
            reply = await self._call_conversation(message)
        except Exception as e:
            _LOGGER.error("Santa Chat error: %s", e)
            reply = self._get_busy_message()

        self._is_typing = False
        self._last_reply = reply

        self._chat_history.append(
            {"role": "santa", "text": reply, "time": datetime.now().isoformat()}
        )

        if len(self._chat_history) > 30:
            self._chat_history = self._chat_history[-30:]

        # Update coordinator data so the sensor exposes new attributes
        self.async_set_updated_data(self.get_attributes())

        # Note: TTS is handled by the card, not the integration.
        # The card's toggle controls whether browser and/or media player TTS fires.
        # The speaker button on each reply also calls TTS directly from the card.

        return reply

    # Kid-friendly messages for when the LLM has errors
    _SANTA_BUSY_MESSAGES = [
        "Ho ho ho! Santa is getting a cookie right now, he will be back in a moment!",
        "Ho ho ho! Mrs. Claus needs me in the kitchen — try again in a moment!",
        "Ho ho ho! The elves are polishing my sleigh bells, ask me again soon!",
        "Ho ho ho! I'm feeding the reindeer right now, be right back!",
        "Ho ho ho! I'm checking my Nice List twice — try again in a moment!",
        "Ho ho ho! The workshop is very busy right now, I'll be right back!",
    ]

    # Patterns that indicate an LLM/API error in the reply text
    _ERROR_PATTERNS = [
        "sorry, i had a problem",
        "experiencing high demand",
        "rate limit",
        "quota exceeded",
        "timed out",
        "timeout",
        "unavailable",
        "503",
        "429",
        "internal error",
        "service unavailable",
        "try again later",
        "an error occurred",
        "something went wrong",
        "unable to process",
        "connection error",
        "failed to generate",
    ]

    def _is_error_reply(self, reply: str) -> bool:
        """Check if the reply is actually an LLM error message."""
        if not reply:
            return True
        reply_lower = reply.lower()
        for pattern in self._ERROR_PATTERNS:
            if pattern in reply_lower:
                return True
        return False

    def _get_busy_message(self) -> str:
        """Get a random kid-friendly Santa-is-busy message."""
        return random.choice(self._SANTA_BUSY_MESSAGES)

    async def _call_conversation(self, message: str) -> str:
        """Call HA conversation service."""
        kid_name = self.kid_name
        pronouns = self.entry.data.get(CONF_KID_PRONOUNS, "they/them")

        context = f"[Context: Talking to {kid_name} ({pronouns})"
        if self._wish_list_items:
            context += f". Wish list: {', '.join(self._wish_list_items)}"
        context += f"]\n\n{message}"

        try:
            response = await self.hass.services.async_call(
                "conversation",
                "process",
                {
                    "text": context,
                    "agent_id": self.agent_id or None,
                    "language": self.hass.config.language or "en",
                },
                return_response=True,
                blocking=True,
            )

            if response:
                reply = (
                    response.get("speech", {}).get("plain", {}).get("speech")
                    or response.get("response", {})
                    .get("speech", {})
                    .get("plain", {})
                    .get("speech")
                    or ""
                )
                # Check if the reply is actually an LLM error message
                # (e.g. Google Gemini 503 "high demand", rate limits, timeouts)
                if self._is_error_reply(reply):
                    busy_msg = self._get_busy_message()
                    _LOGGER.warning(
                        "Santa Chat: LLM returned error, using kid-friendly message: %s",
                        reply[:100] if reply else "(empty)",
                    )
                    return busy_msg
                if reply:
                    return reply
        except Exception as e:
            _LOGGER.error("Santa Chat conversation error: %s", e)

        # Network/service error — also use a kid-friendly message
        return self._get_busy_message()

    async def _speak_reply(self, text: str) -> None:
        """Speak via TTS."""
        tts_service = self.entry.data.get(CONF_TTS_SERVICE, "")
        if not tts_service:
            return

        parts = tts_service.split(".")
        if len(parts) < 2:
            return

        domain = parts[0]
        service = ".".join(parts[1:])
        data: dict[str, Any] = {"message": text}

        tts_entity = self.entry.data.get(CONF_TTS_ENTITY, "")
        tts_media = self.entry.data.get(CONF_TTS_MEDIA_PLAYER, "")

        if tts_entity:
            data["entity_id"] = tts_entity
        if tts_media:
            data["media_player_entity_id"] = tts_media

        await self.hass.services.async_call(domain, service, data)

    async def add_wish(self, wish: str) -> None:
        """Add wish to todo list."""
        todo_entity = self.entry.data.get(CONF_TODO_LIST_ENTITY, "")
        if not todo_entity:
            _LOGGER.warning("Santa Chat: no todo list configured")
            return

        try:
            await self.hass.services.async_call(
                "todo",
                "add_item",
                {
                    "entity_id": todo_entity,
                    "item": wish,
                },
            )
            await self._refresh_wish_list()
        except Exception as e:
            _LOGGER.error("Santa Chat: error adding wish: %s", e)

    async def _refresh_wish_list(self) -> None:
        """Refresh wish list from todo entity."""
        todo_entity = self.entry.data.get(CONF_TODO_LIST_ENTITY, "")
        if not todo_entity:
            self._wish_list_items = []
            return

        state = self.hass.states.get(todo_entity)
        if state:
            items = state.attributes.get("items", [])
            self._wish_list_items = [
                item.get("summary", str(item))
                if isinstance(item, dict)
                else str(item)
                for item in items
            ]
        else:
            self._wish_list_items = []

    async def clear_chat(self) -> None:
        """Clear chat history."""
        self._chat_history = []
        self._last_message = ""
        self._last_reply = ""
        self.async_set_updated_data(self.get_attributes())

    def get_attributes(self) -> dict[str, Any]:
        """Get all attributes for sensor."""
        return {
            "kid_name": self.kid_name,
            "chat_history": self._chat_history,
            "last_message": self._last_message,
            "last_reply": self._last_reply,
            "wish_list_items": self._wish_list_items,
            "is_typing": self._is_typing,
            "santa_prompt": self.entry.data.get(CONF_SANTA_PROMPT, DEFAULT_SANTA_PROMPT),
            "quick_prompts": self.entry.data.get(CONF_QUICK_PROMPTS, DEFAULT_QUICK_PROMPTS),
            "background_image": self.entry.data.get(CONF_BACKGROUND_IMAGE, ""),
            "title": self.entry.data.get(CONF_TITLE, DEFAULT_TITLE),
            "subtitle": self.entry.data.get(CONF_SUBTITLE, DEFAULT_SUBTITLE),
            "agent_id": self.agent_id,
            "tts_browser": self.entry.data.get(CONF_TTS_BROWSER, True),
            "tts_service": self.entry.data.get(CONF_TTS_SERVICE, ""),
            "tts_entity": self.entry.data.get(CONF_TTS_ENTITY, ""),
            "tts_media_player": self.entry.data.get(CONF_TTS_MEDIA_PLAYER, ""),
            "todo_list_entity": self.entry.data.get(CONF_TODO_LIST_ENTITY, ""),
            "auto_welcome": self.entry.data.get(CONF_AUTO_WELCOME, True),
            "kid_pronouns": self.entry.data.get(CONF_KID_PRONOUNS, "they/them"),
            "max_tokens": self.entry.data.get(CONF_MAX_TOKENS, 150),
        }

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data."""
        await self._refresh_wish_list()
        return self.get_attributes()
