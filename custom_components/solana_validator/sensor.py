"""Sensors for Solana Validator."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import VOTE_COST_SOL_PER_DAY
from .coordinator import SolanaConfigEntry
from .entity import SolanaEntity

SOL = "SOL"


@dataclass(frozen=True, kw_only=True)
class SolanaSensorDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    attrs: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    rewards: bool = False


def _days_left(d: dict[str, Any]) -> float | None:
    bal = d.get("identity_balance")
    return round(bal / VOTE_COST_SOL_PER_DAY, 1) if bal is not None else None


STATUS_SENSORS: tuple[SolanaSensorDescription, ...] = (
    SolanaSensorDescription(
        key="status", device_class=SensorDeviceClass.ENUM, options=["active", "delinquent", "not_found"],
        value=lambda d: d.get("status"),
    ),
    SolanaSensorDescription(
        key="stake", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0, value=lambda d: d.get("stake"),
    ),
    SolanaSensorDescription(
        key="commission", native_unit_of_measurement=PERCENTAGE, value=lambda d: d.get("commission"),
    ),
    SolanaSensorDescription(
        key="slots_behind", state_class=SensorStateClass.MEASUREMENT, value=lambda d: d.get("slots_behind"),
        attrs=lambda d: {"last_vote": d.get("last_vote"), "root_slot": d.get("root_slot")},
    ),
    SolanaSensorDescription(
        key="epoch_credits", state_class=SensorStateClass.MEASUREMENT, value=lambda d: d.get("epoch_credits"),
    ),
    SolanaSensorDescription(
        key="identity_balance", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3, value=lambda d: d.get("identity_balance"),
        attrs=lambda d: {"days_of_votes_left": _days_left(d)},
    ),
    SolanaSensorDescription(
        key="skip_rate", native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1, value=lambda d: d.get("skip_rate"),
        attrs=lambda d: {"leader_slots": d.get("leader_slots"), "blocks_produced": d.get("blocks_produced")},
    ),
    SolanaSensorDescription(
        key="epoch", value=lambda d: d.get("epoch"), entity_category=EntityCategory.DIAGNOSTIC,
        attrs=lambda d: {"slot": d.get("slot")},
    ),
    SolanaSensorDescription(
        key="epoch_progress", native_unit_of_measurement=PERCENTAGE, suggested_display_precision=1,
        value=lambda d: d.get("epoch_progress"), entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SolanaSensorDescription(
        key="epoch_time_left", native_unit_of_measurement=UnitOfTime.HOURS, device_class=SensorDeviceClass.DURATION,
        suggested_display_precision=1, value=lambda d: d.get("epoch_hours_left"), entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

REWARD_SENSORS: tuple[SolanaSensorDescription, ...] = (
    SolanaSensorDescription(
        key="commission_reward", native_unit_of_measurement=SOL, suggested_display_precision=3, rewards=True,
        value=lambda d: d.get("commission_reward"), attrs=lambda d: {"epoch": d.get("reward_epoch")},
    ),
    SolanaSensorDescription(
        key="vote_balance", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3, rewards=True, value=lambda d: d.get("vote_balance"),
    ),
    SolanaSensorDescription(
        key="mev_rewards", native_unit_of_measurement=SOL, suggested_display_precision=3, rewards=True,
        value=lambda d: d.get("mev_rewards"),
        attrs=lambda d: {"epoch": d.get("mev_epoch"), "history": d.get("mev_history")},
    ),
    SolanaSensorDescription(
        key="mev_commission", native_unit_of_measurement=PERCENTAGE, rewards=True, value=lambda d: d.get("mev_commission"),
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: SolanaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    rt = entry.runtime_data
    async_add_entities(
        [SolanaSensor(rt.status, d) for d in STATUS_SENSORS] + [SolanaSensor(rt.rewards, d) for d in REWARD_SENSORS]
    )


class SolanaSensor(SolanaEntity, SensorEntity):
    entity_description: SolanaSensorDescription

    def __init__(self, coordinator, description: SolanaSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data or {})

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        fn = self.entity_description.attrs
        return fn(self.coordinator.data or {}) if fn else None
