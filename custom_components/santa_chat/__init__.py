"""Santa Chat integration."""
from __future__ import annotations

import logging
import random
import re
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

        self._error_state = "ok"
        self._last_error = ""
        self._last_error_time = ""
        self._kid_friendly_message = ""
        self._error_count = 0
        self._last_raw_response = ""

        self._question_history: list[str] = []
        self._question_count = 0
        self._last_question_time = ""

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
        self._last_question_time = datetime.now().isoformat()
        self._question_count += 1
        self._question_history.append(message)
        if len(self._question_history) > 20:
            self._question_history = self._question_history[-20:]

        self._is_typing = True
        self._chat_history.append(
            {"role": "kid", "text": message, "time": datetime.now().isoformat()}
        )
        self.async_set_updated_data(self.get_attributes())

        await self._refresh_wish_list()

        # Auto-detect wish requests and add to todo list
        todo_entity = self.entry.data.get(CONF_TODO_LIST_ENTITY, "")
        if todo_entity:
            wish_item = self._detect_wish(message)
            if wish_item:
                _LOGGER.info("Santa Chat: detected wish '%s' from message", wish_item)
                await self.add_wish(wish_item)

        try:
            reply, raw_response, was_error = await self._call_conversation(message)
        except Exception as e:
            _LOGGER.error("Santa Chat error: %s", e)
            reply = self._get_busy_message()
            raw_response = str(e)
            was_error = True

        if was_error:
            self._error_state = "error"
            self._last_error = raw_response or "Unknown error"
            self._last_error_time = datetime.now().isoformat()
            self._kid_friendly_message = reply
            self._error_count += 1
            self._last_raw_response = raw_response
            _LOGGER.warning(
                "Santa Chat: LLM returned error, using kid-friendly message. "
                "Raw response: %s",
                raw_response[:200] if raw_response else "(empty)",
            )
        else:
            self._error_state = "ok"
            self._last_raw_response = raw_response

        self._is_typing = False
        self._last_reply = reply

        self._chat_history.append(
            {"role": "santa", "text": reply, "time": datetime.now().isoformat()}
        )

        if len(self._chat_history) > 30:
            self._chat_history = self._chat_history[-30:]

        self.async_set_updated_data(self.get_attributes())

        return reply

    _SANTA_BUSY_MESSAGES = [
        "Ho ho ho! Santa is getting a cookie right now, he will be back in a moment!",
        "Ho ho ho! Mrs. Claus needs me in the kitchen — try again in a moment!",
        "Ho ho ho! The elves are polishing my sleigh bells, ask me again soon!",
        "Ho ho ho! I'm feeding the reindeer right now, be right back!",
        "Ho ho ho! I'm checking my Nice List twice — try again in a moment!",
        "Ho ho ho! The workshop is very busy right now, I'll be right back!",
    ]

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
        if not reply:
            return True
        reply_lower = reply.lower()
        for pattern in self._ERROR_PATTERNS:
            if pattern in reply_lower:
                return True
        return False

    def _get_busy_message(self) -> str:
        return random.choice(self._SANTA_BUSY_MESSAGES)

    async def _call_conversation(self, message: str) -> tuple[str, str, bool]:
        """Call HA conversation service.

        Returns tuple of (reply, raw_response, was_error).
        """
        kid_name = self.kid_name
        pronouns = self.entry.data.get(CONF_KID_PRONOUNS, "they/them")

        # Build rich context with wish list details
        context = f"[Context: Talking to {kid_name} ({pronouns})."
        if self._wish_list_items:
            context += f" {kid_name}'s Christmas wish list has {len(self._wish_list_items)} item(s): {', '.join(self._wish_list_items)}."
            context += " If asked about the wish list, reference these items warmly. Never promise specific gifts."
        else:
            context += f" {kid_name} hasn't added anything to their wish list yet."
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
                raw_response = str(response)

                if self._is_error_reply(reply):
                    busy_msg = self._get_busy_message()
                    return (busy_msg, reply, True)
                if reply:
                    return (reply, raw_response, False)
                return (self._get_busy_message(), "(empty response)", True)
        except Exception as e:
            _LOGGER.error("Santa Chat conversation error: %s", e)
            return (self._get_busy_message(), str(e), True)

        return (self._get_busy_message(), "(no response)", True)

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
            _LOGGER.info("Santa Chat: added wish '%s' to %s", wish, todo_entity)
        except Exception as e:
            _LOGGER.error("Santa Chat: error adding wish: %s", e)

    # Patterns kids use to ask Santa for presents
    _WISH_PATTERNS = [
        r"(?:i\s+want|iwant)\s+(?:a|an|the|some)?\s*(.+)",
        r"(?:can|may|could)\s+i\s+(?:have|get)\s+(?:a|an|the|some)?\s*(.+)",
        r"(?:will\s+you\s+get\s+me|can\s+you\s+get\s+me|could\s+you\s+get\s+me)\s+(?:a|an|the|some)?\s*(.+)",
        r"(?:for\s+christmas|for\s+a\s+present|for\s+my\s+present)\s*[,:]?\s*(?:i\s+)?(?:want|would\s+like|like)\s+(?:a|an|the|some)?\s*(.+)",
        r"(?:i\s+would\s+like|i'd\s+like|id\s+like)\s+(?:a|an|the|some)?\s*(.+)",
        r"(?:i\s+really\s+want|i\s+really\s+really\s+want)\s+(?:a|an|the|some)?\s*(.+)",
        r"(?:please\s+get\s+me|please\s+bring\s+me)\s+(?:a|an|the|some)?\s*(.+)",
        r"(?:i\s+wish\s+for|i\s+am\s+wishing\s+for)\s+(?:a|an|the|some)?\s*(.+)",
        r"(?:bring\s+me|get\s+me)\s+(?:a|an|the|some)?\s*(.+)\s+for\s+christmas",
        r"(?:my\s+christmas\s+wish\s+is|all\s+i\s+want\s+for\s+christmas\s+is)\s+(.+)",
    ]

    def _detect_wish(self, message: str) -> str | None:
        """Check if the kid's message contains a wish request.

        Returns the wished-for item if detected, or None.
        """
        msg_lower = message.lower().strip()

        for pattern in self._WISH_PATTERNS:
            match = re.match(pattern, msg_lower)
            if match:
                item = match.group(1).strip()
                # Clean up trailing punctuation
                item = re.sub(r'[.!?,;]+$', '', item).strip()
                # Filter out non-wish matches (too short or just articles)
                if len(item) >= 2 and item not in ('a', 'an', 'the', 'some', 'it', 'that', 'this'):
                    return item

        return None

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
                item.get("summary", item.get("title", str(item)))
                if isinstance(item, dict)
                else str(item)
                for item in items
            ]
            _LOGGER.debug("Santa Chat: wish list has %d items", len(self._wish_list_items))
        else:
            self._wish_list_items = []
            _LOGGER.debug("Santa Chat: todo entity %s not found", todo_entity)

    async def clear_chat(self) -> None:
        """Clear chat history."""
        self._chat_history = []
        self._last_message = ""
        self._last_reply = ""
        self.async_set_updated_data(self.get_attributes())

    def get_attributes(self) -> dict[str, Any]:
        """Get all attributes for sensors."""
        return {
            "kid_name": self.kid_name,
            "chat_history": self._chat_history,
            "last_message": self._last_message,
            "last_reply": self._last_reply,
            "wish_list_items": self._wish_list_items,
            "wish_list_count": len(self._wish_list_items),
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
            "error_state": self._error_state,
            "last_error": self._last_error,
            "last_error_time": self._last_error_time,
            "kid_friendly_message": self._kid_friendly_message,
            "error_count": self._error_count,
            "last_raw_response": self._last_raw_response,
            "question_history": self._question_history,
            "question_count": self._question_count,
            "last_question_time": self._last_question_time,
        }

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data."""
        await self._refresh_wish_list()
        return self.get_attributes()
