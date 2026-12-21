"""Base entity for Solana Validator."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator

from .const import DASHBOARD_URL, DOMAIN


class SolanaEntity(CoordinatorEntity[DataUpdateCoordinator]):
    """Common device info for all entities of one vote account."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DataUpdateCoordinator, key: str) -> None:
        super().__init__(coordinator)
        vote = coordinator.vote
        self._attr_unique_id = f"{vote}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, vote)},
            name=f"Solana {vote[:4]}…{vote[-4:]}",
            manufacturer="Solana",
            model="Validator vote account",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=DASHBOARD_URL.format(vote=vote),
        )


class WalletEntity(CoordinatorEntity[DataUpdateCoordinator]):
    """Common device info for all entities of one wallet."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DataUpdateCoordinator, key: str) -> None:
        super().__init__(coordinator)
        wallet = coordinator.wallet
        self._attr_unique_id = f"wallet_{wallet}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"wallet_{wallet}")},
            name=f"Wallet {wallet[:4]}…{wallet[-4:]}",
            manufacturer="Solana",
            model="Wallet portfolio",
            entry_type=DeviceEntryType.SERVICE,
        )
