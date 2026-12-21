"""Wallet portfolio: SOL, native stakes and SPL / Token-2022 tokens priced by Jupiter.

Only public data is read. The wallet address goes to the RPC; Jupiter receives only token mints.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SolanaApi, SolanaApiError
from .const import (
    CONF_COUNT_UNVERIFIED,
    CONF_WALLET,
    DOMAIN,
    LAMPORTS_PER_SOL,
    SOL_MINT,
    TOKEN_PROGRAMS,
    TOP_HOLDINGS,
    U64_MAX,
    WALLET_UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


def _f(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _stake_status(info: dict[str, Any], epoch: int | None) -> str:
    dlg = ((info.get("stake") or {}).get("delegation")) or {}
    if not dlg:
        return "undelegated"
    act, deact = int(dlg.get("activationEpoch", 0)), int(dlg.get("deactivationEpoch", U64_MAX))
    if epoch is None:
        return "active" if deact == U64_MAX else "deactivating"
    if deact != U64_MAX:
        return "deactivating" if deact >= epoch else "inactive"
    return "activating" if act >= epoch else "active"


async def fetch_portfolio(
    api: SolanaApi, wallet: str, meta_cache: dict[str, dict[str, Any]], count_unverified: bool = False
) -> dict[str, Any]:
    """Build the portfolio of one wallet. Raises SolanaApiError when the RPC fails."""
    lamports = await api.balance(wallet)
    accounts: list[dict[str, Any]] = []
    for program in TOKEN_PROGRAMS:
        accounts += await api.token_accounts(wallet, program)
    stakes = await api.stake_accounts(wallet)
    try:
        epoch = (await api.epoch_info()).get("epoch")
    except SolanaApiError:
        epoch = None

    # Token balances by mint (a wallet may hold several accounts of one mint).
    balances: dict[str, float] = {}
    nfts = 0
    for acc in accounts:
        info = (((acc.get("account") or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
        amount = info.get("tokenAmount") or {}
        ui = _f(amount.get("uiAmountString")) if amount.get("uiAmountString") is not None else _f(amount.get("uiAmount"))
        mint = info.get("mint")
        if not mint or not ui:
            continue
        if amount.get("decimals") == 0 and ui == 1:
            nfts += 1
            continue
        balances[mint] = balances.get(mint, 0.0) + ui

    # Stakes
    staked = 0
    counts = {"active": 0, "activating": 0, "deactivating": 0, "inactive": 0, "undelegated": 0}
    validators: set[str] = set()
    for acc in stakes:
        parsed = (((acc.get("account") or {}).get("data") or {}).get("parsed")) or {}
        info = parsed.get("info") or {}
        staked += int((acc.get("account") or {}).get("lamports", 0))
        st = _stake_status(info, epoch)
        counts[st] += 1
        voter = (((info.get("stake") or {}).get("delegation")) or {}).get("voter")
        if voter:
            validators.add(voter)

    # Prices and metadata (only mints leave Home Assistant).
    mints = [SOL_MINT, *balances]
    prices: dict[str, dict[str, Any]] = {}
    try:
        prices = await api.jup_prices(mints)
        missing = [m for m in balances if m not in meta_cache]
        if missing:
            found = await api.jup_tokens(missing)
            for m in missing:
                meta_cache[m] = found.get(m) or {}
    except SolanaApiError as err:
        _LOGGER.debug("Jupiter failed: %s", err)

    sol_price = _f((prices.get(SOL_MINT) or {}).get("usdPrice"))
    sol_change = _f((prices.get(SOL_MINT) or {}).get("priceChange24h"))
    sol = lamports / LAMPORTS_PER_SOL
    staked_sol = staked / LAMPORTS_PER_SOL

    holdings: list[dict[str, Any]] = []
    tokens_usd = unverified_usd = 0.0
    unpriced = unverified = 0
    change_usd = 0.0
    for mint, amount in balances.items():
        meta, price = meta_cache.get(mint) or {}, prices.get(mint) or {}
        usd_price = _f(price.get("usdPrice"))
        verified = bool(meta.get("isVerified")) or "verified" in (meta.get("tags") or [])
        usd = amount * usd_price if usd_price is not None else None
        counted = usd is not None and (verified or count_unverified)
        if usd is None:
            unpriced += 1
        elif counted:
            tokens_usd += usd
            pc = _f(price.get("priceChange24h"))
            if pc is not None and pc > -100:
                change_usd += usd - usd / (1 + pc / 100)
        else:
            unverified += 1
            unverified_usd += usd
        holdings.append(
            {
                "mint": mint,
                "symbol": meta.get("symbol") or f"{mint[:4]}…",
                "name": meta.get("name"),
                "amount": round(amount, 6),
                "price": usd_price,
                "usd": round(usd, 2) if usd is not None else None,
                "change_24h": _f(price.get("priceChange24h")),
                "verified": verified,
                "counted": counted,
            }
        )
    holdings.sort(key=lambda h: (not h["counted"], -(h["usd"] or 0)))

    sol_usd = sol * sol_price if sol_price is not None else None
    staked_usd = staked_sol * sol_price if sol_price is not None else None
    total_usd = (sol_usd or 0) + (staked_usd or 0) + tokens_usd if sol_price is not None else None
    if sol_price is not None and sol_change is not None and sol_change > -100:
        base = sol_usd + staked_usd
        change_usd += base - base / (1 + sol_change / 100)
    alloc: dict[str, float] = {}
    if total_usd:
        alloc = {"SOL": round(100 * sol_usd / total_usd, 1), "Staked SOL": round(100 * staked_usd / total_usd, 1)}
        for h in holdings:
            if h["counted"] and len(alloc) < 8 and h["usd"]:
                alloc[h["symbol"]] = round(100 * h["usd"] / total_usd, 1)
        rest = round(100 - sum(alloc.values()), 1)
        if rest > 0.05:
            alloc["Other"] = rest
    return {
        "epoch": epoch,
        "sol": round(sol, 9),
        "sol_price": sol_price,
        "sol_change_24h": sol_change,
        "staked_sol": round(staked_sol, 9),
        "stake_accounts": len(stakes),
        "stake_status": counts,
        "stake_validators": len(validators),
        "tokens_usd": round(tokens_usd, 2),
        "token_count": len(balances),
        "nft_count": nfts,
        "unpriced_count": unpriced,
        "unverified_count": unverified,
        "unverified_usd": round(unverified_usd, 2),
        "count_unverified": count_unverified,
        "holdings": holdings[:TOP_HOLDINGS],
        "total_usd": round(total_usd, 2) if total_usd is not None else None,
        "total_sol": round(total_usd / sol_price, 4) if total_usd is not None and sol_price else None,
        "change_24h_usd": round(change_usd, 2) if total_usd is not None else None,
        "change_24h_pct": round(100 * change_usd / (total_usd - change_usd), 2) if total_usd and total_usd - change_usd else None,
        "allocation": alloc,
    }


class WalletCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Portfolio of one wallet (every 15 minutes)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: SolanaApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} wallet", update_interval=WALLET_UPDATE_INTERVAL)
        self.api = api
        self.wallet: str = entry.data[CONF_WALLET]
        self.count_unverified: bool = entry.options.get(CONF_COUNT_UNVERIFIED, False)
        self.meta: dict[str, dict[str, Any]] = {}

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            return await fetch_portfolio(self.api, self.wallet, self.meta, self.count_unverified)
        except SolanaApiError as err:
            raise UpdateFailed(str(err)) from err
