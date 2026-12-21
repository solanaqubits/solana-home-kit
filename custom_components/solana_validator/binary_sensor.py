"""Binary sensor: validator is delinquent."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SolanaConfigEntry
from .entity import SolanaEntity


async def async_setup_entry(hass: HomeAssistant, entry: SolanaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([DelinquentSensor(entry.runtime_data.status, "delinquent")])


class DelinquentSensor(SolanaEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        status = (self.coordinator.data or {}).get("status")
        return None if status is None else status != "active"
