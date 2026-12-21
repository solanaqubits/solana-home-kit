"""Minimal async client for Solana JSON-RPC and the Jito Kobe API."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import JITO_URL


class SolanaApiError(Exception):
    """Raised when an API call fails."""


class SolanaApi:
    """Read-only Solana RPC client. Uses only public data, no keys."""

    def __init__(self, session: aiohttp.ClientSession, rpc_url: str) -> None:
        self._session = session
        self._rpc_url = rpc_url
        self._id = 0

    async def _rpc(self, method: str, params: list[Any] | None = None) -> Any:
        self._id += 1
        body = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or []}
        try:
            async with asyncio.timeout(30):
                resp = await self._session.post(self._rpc_url, json=body)
                if resp.status != 200:
                    raise SolanaApiError(f"{method}: HTTP {resp.status}")
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise SolanaApiError(f"{method}: {err}") from err
        if not isinstance(data, dict) or "error" in data:
            raise SolanaApiError(f"{method}: {data.get('error') if isinstance(data, dict) else data}")
        return data.get("result")

    async def epoch_info(self) -> dict[str, Any]:
        return await self._rpc("getEpochInfo", [{"commitment": "confirmed"}])

    async def vote_account(self, vote: str) -> tuple[str, dict[str, Any]] | None:
        """Return ('current'|'delinquent', account) or None when not found."""
        res = await self._rpc("getVoteAccounts", [{"votePubkey": vote, "commitment": "confirmed"}])
        for group in ("current", "delinquent"):
            for acc in (res or {}).get(group, []):
                if acc.get("votePubkey") == vote:
                    return group, acc
        return None

    async def balance(self, pubkey: str) -> int:
        res = await self._rpc("getBalance", [pubkey, {"commitment": "confirmed"}])
        return int(res["value"])

    async def block_production(self, identity: str) -> tuple[int, int] | None:
        res = await self._rpc("getBlockProduction", [{"identity": identity, "commitment": "confirmed"}])
        val = (res or {}).get("value", {}).get("byIdentity", {}).get(identity)
        return (int(val[0]), int(val[1])) if val else None

    async def inflation_reward(self, vote: str) -> dict[str, Any] | None:
        res = await self._rpc("getInflationReward", [[vote]])
        return res[0] if res else None

    async def jito(self, vote: str) -> list[dict[str, Any]]:
        try:
            async with asyncio.timeout(30):
                resp = await self._session.get(JITO_URL.format(vote=vote))
                if resp.status == 404:
                    return []
                if resp.status != 200:
                    raise SolanaApiError(f"jito: HTTP {resp.status}")
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise SolanaApiError(f"jito: {err}") from err
        return data if isinstance(data, list) else []
