"""Config flow for Santa Chat integration."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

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
    CONF_TIMEZONE,
    CONF_TITLE,
    CONF_TODO_LIST_ENTITY,
    CONF_TRACKER_ENABLED,
    CONF_TRACKER_PREFIX,
    CONF_TTS_BROWSER,
    CONF_TTS_ENTITY,
    CONF_TTS_MEDIA_PLAYER,
    CONF_TTS_SERVICE,
    CONF_WISH_LIST_LABEL,
    DEFAULT_QUICK_PROMPTS,
    DEFAULT_SANTA_PROMPT,
    DEFAULT_SUBTITLE,
    DEFAULT_TIMEZONE,
    DEFAULT_TITLE,
    DEFAULT_TRACKER_PREFIX,
    DEFAULT_WISH_LIST_LABEL,
    DOMAIN,
)


class SantaChatConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Santa Chat."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._santa_data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Get the options flow for this handler."""
        return SantaChatOptionsFlow(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 1 — kid setup."""
        if user_input is not None:
            self._santa_data = user_input
            return await self.async_step_agent()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_KID_NAME, default=""): str,
                    vol.Optional(CONF_KID_PRONOUNS, default="they/them"): str,
                    vol.Required(CONF_TITLE, default=DEFAULT_TITLE): str,
                    vol.Required(CONF_SUBTITLE, default=DEFAULT_SUBTITLE): str,
                    vol.Optional(CONF_BACKGROUND_IMAGE, default=""): str,
                }
            ),
        )

    async def async_step_agent(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2 — agent + prompt."""
        if user_input is not None:
            self._santa_data.update(user_input)
            return await self.async_step_tts()

        return self.async_show_form(
            step_id="agent",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_AGENT_ID, default=""): str,
                    vol.Required(
                        CONF_SANTA_PROMPT, default=DEFAULT_SANTA_PROMPT
                    ): str,
                    vol.Optional(CONF_MAX_TOKENS, default=150): int,
                    vol.Optional(CONF_AUTO_WELCOME, default=True): bool,
                }
            ),
        )

    async def async_step_tts(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 3 — TTS + wish list."""
        if user_input is not None:
            self._santa_data.update(user_input)
            return await self.async_step_tracker()

        return self.async_show_form(
            step_id="tts",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_TTS_BROWSER, default=True): bool,
                    vol.Optional(CONF_TTS_SERVICE, default=""): str,
                    vol.Optional(CONF_TTS_ENTITY, default=""): str,
                    vol.Optional(CONF_TTS_MEDIA_PLAYER, default=""): str,
                    vol.Optional(CONF_TODO_LIST_ENTITY, default=""): str,
                    vol.Optional(
                        CONF_WISH_LIST_LABEL, default=DEFAULT_WISH_LIST_LABEL
                    ): str,
                }
            ),
        )

    async def async_step_tracker(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 4 — Santa Tracker integration (optional).

        If enabled, Santa Chat reads tracker sensors (sensor.{prefix}_*)
        and injects live location/speed/presents data into conversations.
        """
        if user_input is not None:
            self._santa_data.update(user_input)
            data = {
                CONF_KID_NAME: self._santa_data.get(CONF_KID_NAME, ""),
                CONF_KID_PRONOUNS: self._santa_data.get(
                    CONF_KID_PRONOUNS, "they/them"
                ),
                CONF_TITLE: self._santa_data.get(CONF_TITLE, DEFAULT_TITLE),
                CONF_SUBTITLE: self._santa_data.get(
                    CONF_SUBTITLE, DEFAULT_SUBTITLE
                ),
                CONF_BACKGROUND_IMAGE: self._santa_data.get(
                    CONF_BACKGROUND_IMAGE, ""
                ),
                CONF_AGENT_ID: self._santa_data.get(CONF_AGENT_ID, ""),
                CONF_SANTA_PROMPT: self._santa_data.get(
                    CONF_SANTA_PROMPT, DEFAULT_SANTA_PROMPT
                ),
                CONF_MAX_TOKENS: self._santa_data.get(CONF_MAX_TOKENS, 150),
                CONF_AUTO_WELCOME: self._santa_data.get(CONF_AUTO_WELCOME, True),
                CONF_TTS_BROWSER: self._santa_data.get(CONF_TTS_BROWSER, True),
                CONF_TTS_SERVICE: self._santa_data.get(CONF_TTS_SERVICE, ""),
                CONF_TTS_ENTITY: self._santa_data.get(CONF_TTS_ENTITY, ""),
                CONF_TTS_MEDIA_PLAYER: self._santa_data.get(
                    CONF_TTS_MEDIA_PLAYER, ""
                ),
                CONF_TODO_LIST_ENTITY: self._santa_data.get(
                    CONF_TODO_LIST_ENTITY, ""
                ),
                CONF_WISH_LIST_LABEL: self._santa_data.get(
                    CONF_WISH_LIST_LABEL, DEFAULT_WISH_LIST_LABEL
                ),
                CONF_QUICK_PROMPTS: DEFAULT_QUICK_PROMPTS,
                CONF_TRACKER_ENABLED: self._santa_data.get(
                    CONF_TRACKER_ENABLED, False
                ),
                CONF_TRACKER_PREFIX: self._santa_data.get(
                    CONF_TRACKER_PREFIX, DEFAULT_TRACKER_PREFIX
                ),
                CONF_TIMEZONE: self._santa_data.get(
                    CONF_TIMEZONE, DEFAULT_TIMEZONE
                ),
            }
            return self.async_create_entry(
                title=f"Santa Chat — {data[CONF_KID_NAME]}",
                data=data,
            )

        return self.async_show_form(
            step_id="tracker",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_TRACKER_ENABLED, default=False): bool,
                    vol.Optional(
                        CONF_TRACKER_PREFIX, default=DEFAULT_TRACKER_PREFIX
                    ): str,
                    vol.Optional(
                        CONF_TIMEZONE, default=DEFAULT_TIMEZONE
                    ): str,
                }
            ),
        )


class SantaChatOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow for Santa Chat."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage the options."""
        if user_input is not None:
            data = {**self._config_entry.data, **user_input}
            self.hass.config_entries.async_update_entry(
                self._config_entry, data=data
            )
            await self.hass.config_entries.async_reload(
                self._config_entry.entry_id
            )
            return self.async_create_entry(title="", data={})

        c = self._config_entry.data
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_KID_NAME, default=c.get(CONF_KID_NAME, "")): str,
                    vol.Optional(
                        CONF_KID_PRONOUNS,
                        default=c.get(CONF_KID_PRONOUNS, "they/them"),
                    ): str,
                    vol.Required(
                        CONF_TITLE, default=c.get(CONF_TITLE, DEFAULT_TITLE)
                    ): str,
                    vol.Required(
                        CONF_SUBTITLE, default=c.get(CONF_SUBTITLE, DEFAULT_SUBTITLE)
                    ): str,
                    vol.Optional(
                        CONF_BACKGROUND_IMAGE,
                        default=c.get(CONF_BACKGROUND_IMAGE, ""),
                    ): str,
                    vol.Required(
                        CONF_AGENT_ID, default=c.get(CONF_AGENT_ID, "")
                    ): str,
                    vol.Required(
                        CONF_SANTA_PROMPT,
                        default=c.get(CONF_SANTA_PROMPT, DEFAULT_SANTA_PROMPT),
                    ): str,
                    vol.Optional(
                        CONF_MAX_TOKENS, default=c.get(CONF_MAX_TOKENS, 150)
                    ): int,
                    vol.Optional(
                        CONF_AUTO_WELCOME,
                        default=c.get(CONF_AUTO_WELCOME, True),
                    ): bool,
                    vol.Optional(
                        CONF_TTS_BROWSER,
                        default=c.get(CONF_TTS_BROWSER, True),
                    ): bool,
                    vol.Optional(
                        CONF_TTS_SERVICE, default=c.get(CONF_TTS_SERVICE, "")
                    ): str,
                    vol.Optional(
                        CONF_TTS_ENTITY, default=c.get(CONF_TTS_ENTITY, "")
                    ): str,
                    vol.Optional(
                        CONF_TTS_MEDIA_PLAYER,
                        default=c.get(CONF_TTS_MEDIA_PLAYER, ""),
                    ): str,
                    vol.Optional(
                        CONF_TODO_LIST_ENTITY,
                        default=c.get(CONF_TODO_LIST_ENTITY, ""),
                    ): str,
                    vol.Optional(
                        CONF_WISH_LIST_LABEL,
                        default=c.get(CONF_WISH_LIST_LABEL, DEFAULT_WISH_LIST_LABEL),
                    ): str,
                    vol.Optional(
                        CONF_TRACKER_ENABLED,
                        default=c.get(CONF_TRACKER_ENABLED, False),
                    ): bool,
                    vol.Optional(
                        CONF_TRACKER_PREFIX,
                        default=c.get(CONF_TRACKER_PREFIX, DEFAULT_TRACKER_PREFIX),
                    ): str,
                    vol.Optional(
                        CONF_TIMEZONE,
                        default=c.get(CONF_TIMEZONE, DEFAULT_TIMEZONE),
                    ): str,
                }
            ),
        )
