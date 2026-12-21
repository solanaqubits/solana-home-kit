"""Read-only RPC passthrough for dashboards (the public RPC rejects browser origins).

Only methods needed to look up a validator, list a wallet's stake accounts and build
staking transactions are allowed.
The transaction itself is signed and sent by the user's wallet, never by Home Assistant.
"""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .api import SolanaApiError
from .const import DOMAIN, PUBKEY_RE

READ_METHODS = (
    "getVoteAccounts",
    "getStakeMinimumDelegation",
    "getMinimumBalanceForRentExemption",
    "getBalance",
    "getLatestBlockhash",
    "getEpochInfo",
    "getSignatureStatuses",
    "getProgramAccounts",
)

STAKE_PROGRAM = "Stake11111111111111111111111111111111111111"


def _is_stake_list_query(params: list[Any]) -> bool:
    """Only "stake accounts whose staker/withdrawer is this wallet" is allowed."""
    if len(params) != 2 or params[0] != STAKE_PROGRAM or not isinstance(params[1], dict):
        return False
    cfg = params[1]
    filters = cfg.get("filters")
    if cfg.get("encoding") != "jsonParsed" or not isinstance(filters, list) or len(filters) != 2:
        return False
    size, mem = filters
    memcmp = mem.get("memcmp") if isinstance(mem, dict) else None
    return (
        size == {"dataSize": 200}
        and isinstance(memcmp, dict)
        and memcmp.get("offset") in (12, 44)
        and isinstance(memcmp.get("bytes"), str)
        and re.match(PUBKEY_RE, memcmp["bytes"]) is not None
        and set(cfg) <= {"encoding", "filters", "commitment"}
    )


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_rpc)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/rpc",
        vol.Required("method"): vol.In(READ_METHODS),
        vol.Optional("params", default=list): vol.All(list, vol.Length(max=3)),
    }
)
@websocket_api.async_response
async def ws_rpc(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    params = msg["params"]
    if msg["method"] == "getVoteAccounts" and not (params and isinstance(params[0], dict) and isinstance(params[0].get("votePubkey"), str)):
        connection.send_error(msg["id"], "invalid_format", "getVoteAccounts needs a votePubkey filter")
        return
    if msg["method"] == "getProgramAccounts" and not _is_stake_list_query(params):
        connection.send_error(msg["id"], "invalid_format", "only stake accounts of one wallet can be listed")
        return
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if getattr(e, "runtime_data", None)]
    if not entries:
        connection.send_error(msg["id"], "not_loaded", "Add the Solana Validator integration first")
        return
    try:
        result = await entries[0].runtime_data.api.rpc(msg["method"], params)
    except SolanaApiError as err:
        connection.send_error(msg["id"], "rpc_error", str(err))
        return
    connection.send_result(msg["id"], result)
