"""Binary sensors: validator is delinquent, vote account cannot cover the VAT."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import LOW_VAT_EPOCHS
from .coordinator import SolanaConfigEntry
from .entity import SolanaEntity


async def async_setup_entry(hass: HomeAssistant, entry: SolanaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    status = entry.runtime_data.status
    async_add_entities([DelinquentSensor(status, "delinquent"), LowVatSensor(status, "vat_low")])


class DelinquentSensor(SolanaEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        status = (self.coordinator.data or {}).get("status")
        return None if status is None else status != "active"


class LowVatSensor(SolanaEntity, BinarySensorEntity):
    """On when the vote account covers fewer than LOW_VAT_EPOCHS epochs of VAT."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        epochs = (self.coordinator.data or {}).get("vat_epochs_left")
        return None if epochs is None else epochs < LOW_VAT_EPOCHS

    @property
    def extra_state_attributes(self) -> dict:
        d = self.coordinator.data or {}
        return {"epochs_left": d.get("vat_epochs_left"), "threshold_epochs": LOW_VAT_EPOCHS}
