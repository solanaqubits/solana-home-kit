"""Minimal async client for Solana JSON-RPC and public validator APIs."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp

from .const import (
    JITO_URL,
    JUP_PRICE_BATCH,
    JUP_PRICE_URL,
    JUP_TOKENS_BATCH,
    JUP_TOKENS_URL,
    STAKE_PROGRAM,
    STAKEWIZ_STAKES_URL,
    STAKEWIZ_URL,
    TRILLIUM_URL,
)


class SolanaApiError(Exception):
    """Raised when an API call fails."""


class SolanaApi:
    """Read-only client. Uses only public data, never keys."""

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

    async def rpc(self, method: str, params: list[Any] | None = None) -> Any:
        """Public passthrough used by the read-only websocket command."""
        return await self._rpc(method, params)

    async def _get(self, name: str, url: str) -> Any:
        """GET JSON. Returns None on 404."""
        try:
            async with asyncio.timeout(30):
                resp = await self._session.get(url)
                if resp.status == 404:
                    return None
                if resp.status != 200:
                    raise SolanaApiError(f"{name}: HTTP {resp.status}")
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise SolanaApiError(f"{name}: {err}") from err

    async def epoch_info(self) -> dict[str, Any]:
        return await self._rpc("getEpochInfo", [{"commitment": "confirmed"}])

    async def slot_seconds(self) -> float | None:
        """Average slot time over the last few minutes."""
        res = await self._rpc("getRecentPerformanceSamples", [5]) or []
        slots = sum(s.get("numSlots", 0) for s in res)
        secs = sum(s.get("samplePeriodSecs", 0) for s in res)
        return secs / slots if slots else None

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

    async def account_size(self, pubkey: str) -> int | None:
        res = await self._rpc("getAccountInfo", [pubkey, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}}])
        val = (res or {}).get("value")
        return int(val["space"]) if val and val.get("space") is not None else None

    async def rent_exempt(self, size: int) -> int:
        return int(await self._rpc("getMinimumBalanceForRentExemption", [size]))

    async def block_production(self, identity: str) -> tuple[int, int] | None:
        res = await self._rpc("getBlockProduction", [{"identity": identity, "commitment": "confirmed"}])
        val = (res or {}).get("value", {}).get("byIdentity", {}).get(identity)
        return (int(val[0]), int(val[1])) if val else None

    async def inflation_reward(self, vote: str) -> dict[str, Any] | None:
        res = await self._rpc("getInflationReward", [[vote]])
        return res[0] if res else None

    async def jito(self, vote: str) -> list[dict[str, Any]]:
        data = await self._get("jito", JITO_URL.format(vote=vote))
        return data if isinstance(data, list) else []

    async def stakewiz(self, vote: str) -> dict[str, Any] | None:
        data = await self._get("stakewiz", STAKEWIZ_URL.format(vote=vote))
        return data if isinstance(data, dict) else None

    async def stakewiz_stakes(self, vote: str) -> dict[str, Any] | None:
        data = await self._get("stakewiz stakes", STAKEWIZ_STAKES_URL.format(vote=vote))
        if isinstance(data, list):
            data = data[0] if data else None
        return data if isinstance(data, dict) else None

    async def trillium(self, vote: str) -> list[dict[str, Any]]:
        data = await self._get("trillium", TRILLIUM_URL.format(vote=vote))
        if isinstance(data, dict):
            data = [data]
        return [d for d in data or [] if isinstance(d, dict) and isinstance(d.get("epoch"), int)]

    async def token_accounts(self, owner: str, program: str) -> list[dict[str, Any]]:
        res = await self._rpc("getTokenAccountsByOwner", [owner, {"programId": program}, {"encoding": "jsonParsed", "commitment": "confirmed"}])
        return (res or {}).get("value") or []

    async def stake_accounts(self, withdrawer: str) -> list[dict[str, Any]]:
        """Stake accounts whose withdraw authority is this wallet."""
        flt = [{"dataSize": 200}, {"memcmp": {"offset": 44, "bytes": withdrawer}}]
        return await self._rpc("getProgramAccounts", [STAKE_PROGRAM, {"encoding": "jsonParsed", "filters": flt}]) or []

    async def jup_prices(self, mints: list[str]) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for i in range(0, len(mints), JUP_PRICE_BATCH):
            data = await self._get("jupiter price", JUP_PRICE_URL.format(ids=",".join(mints[i : i + JUP_PRICE_BATCH])))
            if isinstance(data, dict):
                out.update({k: v for k, v in data.items() if isinstance(v, dict)})
        return out

    async def jup_tokens(self, mints: list[str]) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for i in range(0, len(mints), JUP_TOKENS_BATCH):
            data = await self._get("jupiter tokens", JUP_TOKENS_URL.format(ids=",".join(mints[i : i + JUP_TOKENS_BATCH])))
            for t in data if isinstance(data, list) else []:
                if isinstance(t, dict) and isinstance(t.get("id"), str):
                    out[t["id"]] = t
        return out
