"""Sensors for Solana Validator."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SolanaConfigEntry, WalletRuntime
from .entity import SolanaEntity, WalletEntity

SOL = "SOL"
USD = "USD"


@dataclass(frozen=True, kw_only=True)
class SolanaSensorDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    attrs: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    rewards: bool = False
    extra: bool = False  # needs the optional Stakewiz/Trillium sources


def _gross(key: str) -> Callable[[dict[str, Any]], float | None]:
    return lambda d: round(d[key] / 1e9, 4) if isinstance(d.get(key), (int, float)) else None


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
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SolanaSensorDescription(
        key="epoch_rewards_gross", native_unit_of_measurement=SOL, suggested_display_precision=3,
        value=_gross("epoch_credits"), attrs=lambda d: {"previous_epoch": _gross("prev_epoch_credits")(d)},
    ),
    SolanaSensorDescription(
        key="identity_balance", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3, value=lambda d: d.get("identity_balance"),
    ),
    SolanaSensorDescription(
        key="vote_balance", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3, value=lambda d: d.get("vote_balance"),
        attrs=lambda d: {"rent_exempt": d.get("vote_rent_exempt"), "vat_per_epoch": d.get("vat_sol")},
    ),
    SolanaSensorDescription(
        key="vat_runway", native_unit_of_measurement=UnitOfTime.DAYS, device_class=SensorDeviceClass.DURATION,
        suggested_display_precision=1, value=lambda d: d.get("vat_days_left"),
        attrs=lambda d: {"epochs": d.get("vat_epochs_left"), "vat_per_epoch": d.get("vat_sol")},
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
        attrs=lambda d: {"slot_seconds": d.get("slot_seconds"), "epoch_days": d.get("epoch_days")},
    ),
)

REWARD_SENSORS: tuple[SolanaSensorDescription, ...] = (
    SolanaSensorDescription(
        key="commission_reward", native_unit_of_measurement=SOL, suggested_display_precision=3, rewards=True,
        value=lambda d: d.get("commission_reward"), attrs=lambda d: {"epoch": d.get("reward_epoch")},
    ),
    SolanaSensorDescription(
        key="mev_rewards", native_unit_of_measurement=SOL, suggested_display_precision=3, rewards=True,
        value=lambda d: d.get("mev_rewards"),
        attrs=lambda d: {"epoch": d.get("mev_epoch"), "history": d.get("mev_history")},
    ),
    SolanaSensorDescription(
        key="mev_commission", native_unit_of_measurement=PERCENTAGE, rewards=True, value=lambda d: d.get("mev_commission"),
    ),
    SolanaSensorDescription(
        key="net_income", native_unit_of_measurement=SOL, suggested_display_precision=3, rewards=True, extra=True,
        value=lambda d: d.get("net_income"),
        attrs=lambda d: {
            "epoch": d.get("econ_epoch"), **(d.get("economics") or {}), "history": d.get("net_history"),
            "server_cost_usd_per_epoch": d.get("server_cost_usd_per_epoch"),
        },
    ),
    SolanaSensorDescription(
        key="apy", native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2, rewards=True, extra=True, value=lambda d: d.get("apy"),
        attrs=lambda d: {"staking": d.get("apy_staking"), "mev": d.get("apy_mev"), "trillium": d.get("apy_trillium")},
    ),
    SolanaSensorDescription(
        key="stake_change", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1, rewards=True, extra=True, value=lambda d: d.get("stake_change"),
        attrs=lambda d: {k: d.get(k) for k in ("activating", "deactivating", "activating_count", "deactivating_count")},
    ),
    SolanaSensorDescription(
        key="pool_stake", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0, rewards=True, extra=True, value=lambda d: d.get("pool_stake"),
        attrs=lambda d: {"epoch": d.get("econ_epoch"), "pools": d.get("pools")},
    ),
    SolanaSensorDescription(
        key="wiz_score", state_class=SensorStateClass.MEASUREMENT, suggested_display_precision=1, rewards=True, extra=True,
        value=lambda d: d.get("wiz_score"), attrs=lambda d: {"rank": d.get("wiz_rank"), "superminority": d.get("superminority")},
    ),
    SolanaSensorDescription(
        key="vote_success", native_unit_of_measurement=PERCENTAGE, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2, rewards=True, extra=True, value=lambda d: d.get("vote_success"),
        attrs=lambda d: {"inclusion_success": d.get("inclusion_success"), "uptime": d.get("uptime")},
    ),
    SolanaSensorDescription(
        key="version", rewards=True, extra=True, value=lambda d: d.get("version"), entity_category=EntityCategory.DIAGNOSTIC,
        attrs=lambda d: {"client": d.get("client"), "version_valid": d.get("version_valid")},
    ),
)


WALLET_SENSORS: tuple[SolanaSensorDescription, ...] = (
    SolanaSensorDescription(
        key="total_value", native_unit_of_measurement=USD, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2, value=lambda d: d.get("total_usd"),
        attrs=lambda d: {k: d.get(k) for k in ("total_sol", "change_24h_usd", "change_24h_pct", "sol_price", "allocation")},
    ),
    SolanaSensorDescription(
        key="sol_balance", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3, value=lambda d: d.get("sol"),
    ),
    SolanaSensorDescription(
        key="staked_sol", native_unit_of_measurement=SOL, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=3, value=lambda d: d.get("staked_sol"),
        attrs=lambda d: {"accounts": d.get("stake_accounts"), "validators": d.get("stake_validators"), **(d.get("stake_status") or {})},
    ),
    SolanaSensorDescription(
        key="tokens_value", native_unit_of_measurement=USD, state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2, value=lambda d: d.get("tokens_usd"),
        attrs=lambda d: {
            k: d.get(k)
            for k in ("token_count", "nft_count", "unpriced_count", "unverified_count", "unverified_usd", "count_unverified", "holdings")
        },
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: SolanaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    rt = entry.runtime_data
    if isinstance(rt, WalletRuntime):
        async_add_entities([WalletSensor(rt.wallet, d) for d in WALLET_SENSORS])
        return
    async_add_entities(
        [SolanaSensor(rt.status, d) for d in STATUS_SENSORS]
        + [SolanaSensor(rt.rewards, d) for d in REWARD_SENSORS if rt.rewards.extra or not d.extra]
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


class WalletSensor(WalletEntity, SensorEntity):
    """Portfolio sensor; the recorder keeps the state history, not the holdings list."""

    entity_description: SolanaSensorDescription
    _unrecorded_attributes = frozenset({"holdings", "allocation"})

    def __init__(self, coordinator, description: SolanaSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    native_value = SolanaSensor.native_value
    extra_state_attributes = SolanaSensor.extra_state_attributes
