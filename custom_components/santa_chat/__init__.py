"""Santa Chat integration."""
from __future__ import annotations

import json
import logging
import math
import os
import random
import re
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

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
    CONF_TRACKER_ENABLED,
    CONF_TRACKER_PREFIX,
    CONF_TIMEZONE,
    DEFAULT_TRACKER_PREFIX,
    DEFAULT_TIMEZONE,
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

    # Pre-load route data asynchronously to avoid blocking the event loop
    await coordinator.async_load_route_data()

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

        # Error tracking (for parent troubleshooting sensor)
        self._error_state = "ok"
        self._last_error = ""
        self._last_error_time = ""
        self._kid_friendly_message = ""
        self._error_count = 0
        self._last_raw_response = ""

        # Question tracking (for kid question sensor)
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

        # Refresh wish list before sending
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

        # Track error state for the error sensor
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

    async def _call_conversation(self, message: str) -> tuple[str, str, bool]:
        """Call HA conversation service.

        Returns tuple of (reply, raw_response, was_error).
        - reply: the text shown to the kid (kid-friendly if error)
        - raw_response: the raw LLM response (for parent troubleshooting)
        - was_error: True if the LLM returned an error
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

        # Inject Santa Tracker context if enabled
        tracker_ctx = self._get_tracker_context()
        if tracker_ctx:
            context += f" {tracker_ctx}"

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

                # Check if the reply is actually an LLM error message
                if self._is_error_reply(reply):
                    busy_msg = self._get_busy_message()
                    return (busy_msg, reply, True)
                if reply:
                    return (reply, raw_response, False)
                # Empty reply — treat as error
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
        """Refresh wish list from todo entity using both state attributes and service."""
        todo_entity = self.entry.data.get(CONF_TODO_LIST_ENTITY, "")
        if not todo_entity:
            self._wish_list_items = []
            return

        # Method 1: Read from entity state attributes (fast, always available)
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

    # ── Santa Tracker integration ────────────────────────────

    _route_data_cache: list | None = None

    async def async_load_route_data(self) -> None:
        """Load route data asynchronously to avoid blocking the event loop.

        Called during setup so the data is cached before any sync access.
        """
        await self.hass.async_add_executor_job(self._load_route_data)

    def _load_route_data(self) -> list:
        """Load the bundled Santa route JSON (cached)."""
        if self._route_data_cache is not None:
            return self._route_data_cache
        try:
            route_path = os.path.join(os.path.dirname(__file__), "santa_route.json")
            with open(route_path, "r") as f:
                data = json.load(f)
            self._route_data_cache = data.get("destinations", [])
            _LOGGER.debug("Santa Chat: loaded %d route destinations", len(self._route_data_cache))
        except Exception as e:
            _LOGGER.error("Santa Chat: error loading route data: %s", e)
            self._route_data_cache = []
        return self._route_data_cache

    def _compute_santa_position(self) -> dict[str, Any]:
        """Compute Santa's current position from the bundled route data.

        Uses the same algorithm as Google's Santa Tracker:
        - Maps the route's timestamps to the Christmas Eve window
          (24 Dec 10:00 UTC to 25 Dec 11:00 UTC, 25 hours)
        - Finds the current destination or flight segment
        - Interpolates lat/lon using spherical (haversine) interpolation
        - Interpolates presents delivered proportionally

        Returns a dict compatible with _get_tracker_data().
        """
        route = self._load_route_data()
        if not route or len(route) < 2:
            return {}

        actual_from = route[0].get("departure", 0) or 0
        actual_to = route[-1].get("arrival", 0) or 0
        if actual_to == actual_from:
            return {}

        now = datetime.now(timezone.utc)
        current = now.timestamp() * 1000

        # Google's route timing: 24 Dec 10:00 UTC to 25 Dec 11:00 UTC
        year_start = datetime(
            now.year, 12, 24, 10, 0, 0, tzinfo=timezone.utc
        ).timestamp() * 1000
        year_end = year_start + 90_000_000  # 25 hours in milliseconds

        # Before takeoff — Santa is at the North Pole
        if current < year_start:
            return {
                "last_city": f"{route[0].get('city', 'North Pole')}, {route[0].get('region', '')}",
                "next_city": f"{route[1].get('city', '')}, {route[1].get('region', '')}",
                "latitude": route[0].get("location", {}).get("lat", 84.6),
                "longitude": route[0].get("location", {}).get("lng", 168),
                "presents": 0,
            }

        # Journey complete
        if current >= year_end:
            return {
                "last_city": f"{route[-1].get('city', 'North Pole')}, {route[-1].get('region', '')}",
                "next_city": "Journey complete",
                "latitude": route[-1].get("location", {}).get("lat", 84.6),
                "longitude": route[-1].get("location", {}).get("lng", 168),
                "presents": route[-1].get("presentsDelivered", 0),
            }

        # Find current destination index
        idx = len(route) - 1
        for i, d in enumerate(route):
            departure = d.get("departure", 0) or 0
            if departure == 0:
                continue
            # Map route departure to Christmas Eve window
            adjusted = year_start + (
                (departure - actual_from) / (actual_to - actual_from)
            ) * (year_end - year_start)
            if current <= adjusted:
                idx = i
                break

        current_dest = route[idx]

        def _adj(ts):
            if not ts:
                return 0
            return year_start + ((ts - actual_from) / (actual_to - actual_from)) * (
                year_end - year_start
            )

        if idx == 0:
            # At the North Pole / just departed
            last_dest = route[0]
            next_dest = route[1]
            return {
                "last_city": f"{last_dest.get('city', '')}, {last_dest.get('region', '')}",
                "next_city": f"{next_dest.get('city', '')}, {next_dest.get('region', '')}",
                "latitude": last_dest.get("location", {}).get("lat", 84.6),
                "longitude": last_dest.get("location", {}).get("lng", 168),
                "presents": 0,
            }

        previous = route[idx - 1]
        prev_departure = _adj(previous.get("departure", 0))
        curr_arrival = _adj(current_dest.get("arrival", 0))
        curr_departure = _adj(current_dest.get("departure", 0))

        if current >= curr_arrival:
            # Santa is delivering presents at this destination
            last_dest = current_dest
            next_dest = route[idx + 1] if idx + 1 < len(route) else None

            # Interpolate presents (30% during delivery, 70% after)
            if curr_departure > curr_arrival:
                ratio = 0.3 + ((current - curr_arrival) / (curr_departure - curr_arrival)) * 0.7
                ratio = max(0, min(1, ratio))
            else:
                ratio = 1.0

            presents = previous.get("presentsDelivered", 0) + (
                (current_dest.get("presentsDelivered", 0) - previous.get("presentsDelivered", 0)) * ratio
            )

            return {
                "last_city": f"{last_dest.get('city', '')}, {last_dest.get('region', '')}",
                "next_city": (
                    f"{next_dest.get('city', '')}, {next_dest.get('region', '')}"
                    if next_dest
                    else "Journey complete"
                ),
                "latitude": current_dest.get("location", {}).get("lat", 84.6),
                "longitude": current_dest.get("location", {}).get("lng", 168),
                "presents": int(presents),
            }
        else:
            # Santa is flying between previous and current destination
            last_dest = previous
            next_dest = current_dest

            # Flight progress
            if curr_arrival > prev_departure:
                flight = (current - prev_departure) / (curr_arrival - prev_departure)
                flight = max(0, min(1, flight))
            else:
                flight = 0

            # Interpolate presents (30% during flight)
            presents = previous.get("presentsDelivered", 0) + (
                (current_dest.get("presentsDelivered", 0) - previous.get("presentsDelivered", 0))
                * flight * 0.3
            )

            # Spherical (haversine) interpolation for lat/lon
            lat1 = math.radians(previous.get("location", {}).get("lat", 0))
            lon1 = math.radians(previous.get("location", {}).get("lng", 0))
            lat2 = math.radians(current_dest.get("location", {}).get("lat", 0))
            lon2 = math.radians(current_dest.get("location", {}).get("lng", 0))

            hav = (
                math.sin((lat1 - lat2) / 2) ** 2
                + math.cos(lat1) * math.cos(lat2) * math.sin((lon1 - lon2) / 2) ** 2
            )
            angle = 2 * math.asin(math.sqrt(min(1, hav)))
            sin_angle = math.sin(angle)

            if abs(sin_angle) < 0.000001:
                latitude = previous.get("location", {}).get("lat", 84.6)
                longitude = previous.get("location", {}).get("lng", 168)
            else:
                a = math.sin((1 - flight) * angle) / sin_angle
                b = math.sin(flight * angle) / sin_angle
                x = a * math.cos(lat1) * math.cos(lon1) + b * math.cos(lat2) * math.cos(lon2)
                y = a * math.cos(lat1) * math.sin(lon1) + b * math.cos(lat2) * math.sin(lon2)
                z = a * math.sin(lat1) + b * math.sin(lat2)
                latitude = math.degrees(math.atan2(z, math.sqrt(x * x + y * y)))
                longitude = math.degrees(math.atan2(y, x))

            return {
                "last_city": f"{last_dest.get('city', '')}, {last_dest.get('region', '')}",
                "next_city": f"{next_dest.get('city', '')}, {next_dest.get('region', '')}",
                "latitude": round(latitude, 6),
                "longitude": round(longitude, 6),
                "presents": int(presents),
            }

    def _get_eta_seconds(self) -> int:
        """Compute ETA in seconds based on user's timezone and route data.

        Finds the route destination closest to the user's timezone
        and calculates how many seconds until Santa arrives there.
        Returns 0 if Santa has already arrived or data is unavailable.
        """
        route = self._load_route_data()
        if not route or len(route) < 2:
            return 0

        # Get user's timezone from config, or fall back to HA system timezone
        tz_name = self.entry.data.get(CONF_TIMEZONE, DEFAULT_TIMEZONE) or ""
        if not tz_name:
            tz_name = self.hass.config.time_zone or "UTC"

        try:
            tz = ZoneInfo(tz_name)
            now = datetime.now(timezone.utc)
            # Get UTC offset for this timezone (in seconds)
            offset_td = tz.utcoffset(now)
            offset_seconds = int(offset_td.total_seconds()) if offset_td else 0
        except Exception as e:
            _LOGGER.warning("Santa Chat: could not resolve timezone '%s': %s, using UTC", tz_name, e)
            offset_seconds = 0

        # Find the route destination with the closest timezone offset
        best_dest = None
        best_diff = float("inf")
        for dest in route:
            dest_offset = dest.get("timezone")
            if dest_offset is None:
                continue
            diff = abs(dest_offset - offset_seconds)
            if diff < best_diff:
                best_diff = diff
                best_dest = dest

        if not best_dest or best_diff > 3600 * 3:
            # No close match found — use a default of 14.5 hours after takeoff
            _LOGGER.debug("Santa Chat: no close timezone match in route, using default ETA")
            return self._get_default_eta_seconds()

        # Map the destination's arrival time to the Christmas Eve window
        actual_from = route[0].get("departure", 0) or 0
        actual_to = route[-1].get("arrival", 0) or 0
        if actual_to == actual_from:
            return 0

        year_start = datetime(
            now.year, 12, 24, 10, 0, 0, tzinfo=timezone.utc
        ).timestamp() * 1000
        year_end = year_start + 90_000_000

        dest_arrival = best_dest.get("arrival", 0)
        if not dest_arrival:
            return self._get_default_eta_seconds()

        adjusted_arrival = year_start + (
            (dest_arrival - actual_from) / (actual_to - actual_from)
        ) * (year_end - year_start)

        current = now.timestamp() * 1000
        if current >= adjusted_arrival:
            return 0

        return int((adjusted_arrival - current) / 1000)

    def _get_default_eta_seconds(self) -> int:
        """Compute a default ETA of 14.5 hours after takeoff."""
        now = datetime.now(timezone.utc)
        year_start = datetime(
            now.year, 12, 24, 10, 0, 0, tzinfo=timezone.utc
        ).timestamp() * 1000
        eta_time = year_start + 14.5 * 3600 * 1000  # 14.5 hours after takeoff
        current = now.timestamp() * 1000
        if current >= eta_time:
            return 0
        return int((eta_time - current) / 1000)

    def _get_tracker_data(self) -> dict[str, Any]:
        """Read Santa Tracker sensors and return a dict of tracker values.

        Reads sensors using the configured prefix (default: 'santa').
        Expected sensors (all optional — only reads what exists):
          sensor.{prefix}_tracker_data       — JSON with l/n/a/o/p/li/ni
          sensor.{prefix}_last_destination   — last city name
          sensor.{prefix}_next_destination   — next city name
          sensor.{prefix}_sleigh_speed_live  — speed in mph
          sensor.{prefix}_altitude_live      — altitude in feet
          sensor.{prefix}_journey_complete_live — % complete
          sensor.{prefix}_presents_delivered — presents count
          sensor.{prefix}_presents_delivered_live — presents count (live)
          sensor.{prefix}_cookies_eaten_live — cookies
          sensor.{prefix}_mince_pies_eaten_live — mince pies
          sensor.{prefix}_carrots_eaten_live — carrots
          sensor.{prefix}_milk_drunk_live    — milk in liters
          sensor.{prefix}_ho_ho_hos_live     — ho-ho-hos count
          sensor.{prefix}_homes_visited_live — homes visited
        """
        prefix = self.entry.data.get(CONF_TRACKER_PREFIX, DEFAULT_TRACKER_PREFIX)
        data: dict[str, Any] = {}

        # Helper to read a sensor state as a string
        def _read(entity_suffix: str) -> str | None:
            entity_id = f"sensor.{prefix}_{entity_suffix}"
            state = self.hass.states.get(entity_id)
            if state and state.state not in ("unknown", "unavailable", ""):
                return state.state
            return None

        # Helper to read a sensor state as an int
        def _read_int(entity_suffix: str) -> int | None:
            val = _read(entity_suffix)
            if val is None:
                return None
            try:
                # Handle formatted numbers like "1,234,567"
                clean = val.replace(",", "").replace(".", "")
                return int(clean)
            except (ValueError, TypeError):
                return None

        # Helper to read a sensor state as a float
        def _read_float(entity_suffix: str) -> float | None:
            val = _read(entity_suffix)
            if val is None:
                return None
            try:
                return float(val.replace(",", ""))
            except (ValueError, TypeError):
                return None

        # Read the main tracker JSON sensor
        tracker_json = _read("tracker_data")
        if tracker_json:
            try:
                parsed = json.loads(tracker_json)
                data["last_city"] = parsed.get("l", "")
                data["next_city"] = parsed.get("n", "")
                data["latitude"] = parsed.get("a")
                data["longitude"] = parsed.get("o")
                data["presents"] = parsed.get("p")
            except (json.JSONDecodeError, TypeError):
                pass

        # Read individual sensors (override/ supplement the JSON data)
        if not data.get("last_city"):
            data["last_city"] = _read("last_destination") or ""
        if not data.get("next_city"):
            data["next_city"] = _read("next_destination") or ""
        if data.get("presents") is None:
            data["presents"] = _read_int("presents_delivered") or _read_int("presents_delivered_live")
        data["speed_mph"] = _read_int("sleigh_speed_live")
        data["altitude_ft"] = _read_int("altitude_live")
        data["journey_pct"] = _read_float("journey_complete_live")
        data["cookies"] = _read_int("cookies_eaten_live")
        data["mince_pies"] = _read_int("mince_pies_eaten_live")
        data["carrots"] = _read_int("carrots_eaten_live")
        data["milk_l"] = _read_float("milk_drunk_live")
        data["ho_ho_hos"] = _read_int("ho_ho_hos_live")
        data["homes_visited"] = _read_int("homes_visited_live")

        # Read ETA and distance from external sensors (if they exist)
        data["eta_seconds"] = _read_int("eta_seconds")
        data["distance_away"] = _read_float("distance_away")

        # If no external sensors found, fall back to computed position from bundled route
        if not data.get("last_city") and not data.get("presents"):
            computed = self._compute_santa_position()
            if computed:
                data.update(computed)
                # Compute journey percentage from time
                now = datetime.now(timezone.utc)
                year_start = datetime(
                    now.year, 12, 24, 10, 0, 0, tzinfo=timezone.utc
                ).timestamp() * 1000
                year_end = year_start + 90_000_000
                current = now.timestamp() * 1000
                if current < year_start:
                    data["journey_pct"] = 0.0
                elif current >= year_end:
                    data["journey_pct"] = 100.0
                else:
                    data["journey_pct"] = round(
                        ((current - year_start) / (year_end - year_start)) * 100, 1
                    )

        # Always compute ETA from bundled route if no external ETA sensor exists
        if data.get("eta_seconds") is None:
            data["eta_seconds"] = self._get_eta_seconds()

        return data

    def _get_tracker_context(self) -> str:
        """Build a context string with live Santa Tracker data for the LLM.

        Returns empty string if tracker is disabled or no data available.
        """
        if not self.entry.data.get(CONF_TRACKER_ENABLED, False):
            return ""

        data = self._get_tracker_data()
        if not data:
            return ""

        parts = []

        # Location
        if data.get("last_city"):
            if data.get("next_city") and data["next_city"] != "Journey complete":
                parts.append(f"Santa is currently in {data['last_city']}, heading to {data['next_city']}.")
            else:
                parts.append(f"Santa's last stop was {data['last_city']}.")
        else:
            parts.append("Santa is at the North Pole preparing for his journey.")

        # Speed and altitude
        if data.get("speed_mph"):
            parts.append(f"Flying at approximately {data['speed_mph']:,} mph.")
        if data.get("altitude_ft"):
            parts.append(f"Altitude: {data['altitude_ft']:,} feet.")

        # Presents delivered
        if data.get("presents") is not None:
            parts.append(f"Delivered {data['presents']:,} presents so far.")

        # Journey progress
        if data.get("journey_pct") is not None:
            parts.append(f"Journey is {data['journey_pct']:.1f}% complete.")

        # Fun stats
        fun_facts = []
        if data.get("cookies"):
            fun_facts.append(f"{data['cookies']:,} cookies eaten")
        if data.get("mince_pies"):
            fun_facts.append(f"{data['mince_pies']:,} mince pies")
        if data.get("carrots"):
            fun_facts.append(f"{data['carrots']:,} carrots for the reindeer")
        if data.get("milk_l"):
            fun_facts.append(f"{data['milk_l']:.1f}L of milk drunk")
        if data.get("ho_ho_hos"):
            fun_facts.append(f"{data['ho_ho_hos']:,} ho-ho-hos")
        if fun_facts:
            parts.append(f"Fun stats: {', '.join(fun_facts)}.")

        if not parts:
            return ""

        # Instructions for Santa
        parts.append(
            "If the child asks where Santa is, how fast he's flying, "
            "how many presents he's delivered, or when he'll arrive, "
            "use this real data to answer cheerfully and magically."
        )

        return " ".join(parts)

    def get_attributes(self) -> dict[str, Any]:
        """Get all attributes for sensors."""
        return {
            # Main sensor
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
            "santa_avatar_url": self.entry.data.get("santa_avatar_url", ""),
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
            # Santa Tracker config
            "tracker_enabled": self.entry.data.get(CONF_TRACKER_ENABLED, False),
            "tracker_prefix": self.entry.data.get(CONF_TRACKER_PREFIX, DEFAULT_TRACKER_PREFIX),
            "timezone": self.entry.data.get(CONF_TIMEZONE, DEFAULT_TIMEZONE),
            "tracker_data": self._get_tracker_data() if self.entry.data.get(CONF_TRACKER_ENABLED, False) else {},
            "eta_seconds": self._get_eta_seconds() if self.entry.data.get(CONF_TRACKER_ENABLED, False) else 0,
            # Error sensor attributes
            "error_state": self._error_state,
            "last_error": self._last_error,
            "last_error_time": self._last_error_time,
            "kid_friendly_message": self._kid_friendly_message,
            "error_count": self._error_count,
            "last_raw_response": self._last_raw_response,
            # Kid question sensor attributes
            "question_history": self._question_history,
            "question_count": self._question_count,
            "last_question_time": self._last_question_time,
        }

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch data."""
        await self._refresh_wish_list()
        return self.get_attributes()
