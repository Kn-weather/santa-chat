"""Sensor platform for Santa Chat integration."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import SantaChatCoordinator
from .const import DOMAIN, CONF_KID_NAME


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Santa Chat sensors."""
    coordinator: SantaChatCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        SantaChatSensor(coordinator, entry),
        SantaChatErrorSensor(coordinator, entry),
        SantaChatKidQuestionSensor(coordinator, entry),
    ])


class SantaChatSensor(CoordinatorEntity, SensorEntity):
    """Main Santa Chat sensor — chat status and all config attributes."""

    def __init__(self, coordinator: SantaChatCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        kid_name = entry.data.get(CONF_KID_NAME, "Kid")
        self._attr_unique_id = f"{entry.entry_id}_sensor"
        self._attr_name = f"Santa Chat — {kid_name}"
        self._attr_icon = "mdi:santa"

    @property
    def native_value(self) -> str:
        if not self.coordinator.data:
            return "idle"
        if self.coordinator.data.get("is_typing"):
            return "typing"
        if self.coordinator.data.get("last_reply"):
            return "online"
        return "idle"

    @property
    def extra_state_attributes(self) -> dict:
        if not self.coordinator.data:
            return {}
        return self.coordinator.data

    @property
    def device_info(self):
        kid_name = self._entry.data.get(CONF_KID_NAME, "Kid")
        return {
            "identifiers": {(DOMAIN, self._entry.entry_id)},
            "name": f"Santa Chat — {kid_name}",
            "manufacturer": "North Pole",
            "model": "Santa Communication Device",
        }


class SantaChatErrorSensor(CoordinatorEntity, SensorEntity):
    """Error sensor for parents — shows raw LLM errors for troubleshooting.

    State: 'ok' or 'error'
    Attributes:
      - last_error: the raw LLM error message (or empty if no error)
      - last_error_time: when the error occurred
      - kid_friendly_message: what Santa actually said to the kid
      - error_count: total errors since HA restart
      - last_raw_response: the full raw LLM response (for debugging)
    """

    def __init__(self, coordinator: SantaChatCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        kid_name = entry.data.get(CONF_KID_NAME, "Kid")
        self._attr_unique_id = f"{entry.entry_id}_error_sensor"
        self._attr_name = f"Santa Chat Error — {kid_name}"
        self._attr_icon = "mdi:alert-circle-outline"

    @property
    def native_value(self) -> str:
        if not self.coordinator.data:
            return "ok"
        return self.coordinator.data.get("error_state", "ok")

    @property
    def extra_state_attributes(self) -> dict:
        if not self.coordinator.data:
            return {}
        return {
            "last_error": self.coordinator.data.get("last_error", ""),
            "last_error_time": self.coordinator.data.get("last_error_time", ""),
            "kid_friendly_message": self.coordinator.data.get("kid_friendly_message", ""),
            "error_count": self.coordinator.data.get("error_count", 0),
            "last_raw_response": self.coordinator.data.get("last_raw_response", ""),
        }

    @property
    def device_info(self):
        kid_name = self._entry.data.get(CONF_KID_NAME, "Kid")
        return {
            "identifiers": {(DOMAIN, self._entry.entry_id)},
            "name": f"Santa Chat — {kid_name}",
            "manufacturer": "North Pole",
            "model": "Santa Communication Device",
        }


class SantaChatKidQuestionSensor(CoordinatorEntity, SensorEntity):
    """Kid question sensor — shows the child's latest question.

    State: the latest question text
    Attributes:
      - question_history: list of all questions asked (last 20)
      - question_count: total questions since HA restart
      - last_question_time: when the last question was asked
    """

    def __init__(self, coordinator: SantaChatCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._entry = entry
        kid_name = entry.data.get(CONF_KID_NAME, "Kid")
        self._attr_unique_id = f"{entry.entry_id}_question_sensor"
        self._attr_name = f"Santa Chat Questions — {kid_name}"
        self._attr_icon = "mdi:comment-question-outline"

    @property
    def native_value(self) -> str:
        if not self.coordinator.data:
            return ""
        return self.coordinator.data.get("last_message", "")

    @property
    def extra_state_attributes(self) -> dict:
        if not self.coordinator.data:
            return {}
        return {
            "question_history": self.coordinator.data.get("question_history", []),
            "question_count": self.coordinator.data.get("question_count", 0),
            "last_question_time": self.coordinator.data.get("last_question_time", ""),
        }

    @property
    def device_info(self):
        kid_name = self._entry.data.get(CONF_KID_NAME, "Kid")
        return {
            "identifiers": {(DOMAIN, self._entry.entry_id)},
            "name": f"Santa Chat — {kid_name}",
            "manufacturer": "North Pole",
            "model": "Santa Communication Device",
        }
