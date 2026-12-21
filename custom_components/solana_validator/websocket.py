"""Read-only RPC passthrough for dashboards (the public RPC rejects browser origins).

Only methods needed to look up a validator, list a wallet's stake and token accounts and
build staking transactions are allowed. A second command returns the portfolio of a public
wallet address (balances, stakes, tokens priced by Jupiter).
The transaction itself is signed and sent by the user's wallet, never by Home Assistant.
"""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .api import SolanaApiError
from .const import DOMAIN, PUBKEY_RE, STAKE_PROGRAM, TOKEN_PROGRAMS
from .portfolio import fetch_portfolio

READ_METHODS = (
    "getVoteAccounts",
    "getStakeMinimumDelegation",
    "getMinimumBalanceForRentExemption",
    "getBalance",
    "getLatestBlockhash",
    "getEpochInfo",
    "getSignatureStatuses",
    "getProgramAccounts",
    "getTokenAccountsByOwner",
)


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


def _is_token_list_query(params: list[Any]) -> bool:
    """Only "token accounts of this wallet for the Token or Token-2022 program"."""
    if len(params) != 3 or not isinstance(params[0], str) or re.match(PUBKEY_RE, params[0]) is None:
        return False
    flt, cfg = params[1], params[2]
    return (
        flt in ({"programId": TOKEN_PROGRAMS[0]}, {"programId": TOKEN_PROGRAMS[1]})
        and isinstance(cfg, dict)
        and cfg.get("encoding") == "jsonParsed"
        and set(cfg) <= {"encoding", "commitment"}
    )


def _api(hass: HomeAssistant):
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if getattr(e, "runtime_data", None)]
    return entries[0].runtime_data.api if entries else None


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_rpc)
    websocket_api.async_register_command(hass, ws_portfolio)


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
    if msg["method"] == "getTokenAccountsByOwner" and not _is_token_list_query(params):
        connection.send_error(msg["id"], "invalid_format", "only token accounts of one wallet can be listed")
        return
    api = _api(hass)
    if api is None:
        connection.send_error(msg["id"], "not_loaded", "Add the Solana Validator integration first")
        return
    try:
        result = await api.rpc(msg["method"], params)
    except SolanaApiError as err:
        connection.send_error(msg["id"], "rpc_error", str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/portfolio",
        vol.Required("address"): vol.All(str, vol.Match(PUBKEY_RE)),
        vol.Optional("count_unverified", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_portfolio(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    api = _api(hass)
    if api is None:
        connection.send_error(msg["id"], "not_loaded", "Add the Solana Validator integration first")
        return
    cache = hass.data.setdefault(f"{DOMAIN}_token_meta", {})
    try:
        result = await fetch_portfolio(api, msg["address"], cache, msg["count_unverified"])
    except SolanaApiError as err:
        connection.send_error(msg["id"], "rpc_error", str(err))
        return
    connection.send_result(msg["id"], result)
