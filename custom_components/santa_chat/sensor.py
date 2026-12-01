"""Sensor platform for Santa Chat."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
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
    """Set up Santa Chat sensor."""
    coordinator: SantaChatCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SantaChatSensor(coordinator, entry)])


class SantaChatSensor(CoordinatorEntity, SensorEntity):
    """Santa Chat sensor."""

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
