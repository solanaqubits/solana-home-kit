"""Solana Validator integration: read-only monitoring of a vote account or a wallet portfolio."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import SolanaApi
from . import websocket
from .const import CONF_ENTRY_TYPE, CONF_RPC_URL, DEFAULT_RPC_URL, DOMAIN, TYPE_WALLET
from .coordinator import RewardsCoordinator, SolanaConfigEntry, SolanaRuntime, StatusCoordinator, WalletRuntime
from .portfolio import WalletCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]
WALLET_PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    websocket.async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SolanaConfigEntry) -> bool:
    api = SolanaApi(async_get_clientsession(hass), entry.data.get(CONF_RPC_URL, DEFAULT_RPC_URL))
    if _is_wallet(entry):
        wallet = WalletCoordinator(hass, entry, api)
        await wallet.async_config_entry_first_refresh()
        entry.runtime_data = WalletRuntime(api, wallet)
        await hass.config_entries.async_forward_entry_setups(entry, WALLET_PLATFORMS)
        entry.async_on_unload(entry.add_update_listener(_async_reload))
        return True
    status = StatusCoordinator(hass, entry, api)
    rewards = RewardsCoordinator(hass, entry, api, status)
    await status.async_config_entry_first_refresh()
    await rewards.async_refresh()
    entry.runtime_data = SolanaRuntime(api, status, rewards)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


def _is_wallet(entry: SolanaConfigEntry) -> bool:
    return entry.data.get(CONF_ENTRY_TYPE) == TYPE_WALLET


async def _async_reload(hass: HomeAssistant, entry: SolanaConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SolanaConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, WALLET_PLATFORMS if _is_wallet(entry) else PLATFORMS)
