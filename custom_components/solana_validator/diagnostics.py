"""Diagnostics for Solana Validator (public data only)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_VOTE_ACCOUNT
from .coordinator import SolanaConfigEntry

TO_REDACT = {CONF_VOTE_ACCOUNT, "identity"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: SolanaConfigEntry) -> dict[str, Any]:
    rt = entry.runtime_data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "status": async_redact_data(rt.status.data or {}, TO_REDACT),
        "rewards": rt.rewards.data or {},
    }
