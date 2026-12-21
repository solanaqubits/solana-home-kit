"""Data update coordinators for Solana Validator."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SolanaApi, SolanaApiError
from .const import (
    CONF_EXTRA_SOURCES,
    CONF_SERVER_COST,
    CONF_VOTE_ACCOUNT,
    DEFAULT_SLOT_SECONDS,
    DEFAULT_VAT_SOL,
    DOMAIN,
    LAMPORTS_PER_SOL,
    REWARDS_UPDATE_INTERVAL,
    STATUS_UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class SolanaRuntime:
    """Objects stored on the config entry."""

    api: SolanaApi
    status: StatusCoordinator
    rewards: RewardsCoordinator


@dataclass
class WalletRuntime:
    """Objects stored on a wallet config entry."""

    api: SolanaApi
    wallet: Any  # portfolio.WalletCoordinator


type SolanaConfigEntry = ConfigEntry[SolanaRuntime | WalletRuntime]


def _sol(lamports: Any) -> float | None:
    return lamports / LAMPORTS_PER_SOL if isinstance(lamports, (int, float)) else None


def _num(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


class StatusCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Epoch, vote state, balances and block production (every 5 minutes)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: SolanaApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} status", update_interval=STATUS_UPDATE_INTERVAL)
        self.api = api
        self.vote: str = entry.data[CONF_VOTE_ACCOUNT]
        self.slot_s = DEFAULT_SLOT_SECONDS
        self._rent: tuple[int, int] | None = None  # (account size, lamports)
        self.vat_sol = DEFAULT_VAT_SOL  # updated from Trillium by the rewards coordinator

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            epoch = await self.api.epoch_info()
            found = await self.api.vote_account(self.vote)
        except SolanaApiError as err:
            raise UpdateFailed(str(err)) from err
        try:
            self.slot_s = await self.api.slot_seconds() or self.slot_s
        except SolanaApiError as err:
            _LOGGER.debug("Performance samples failed: %s", err)
        slots_left = epoch["slotsInEpoch"] - epoch["slotIndex"]
        epoch_days = epoch["slotsInEpoch"] * self.slot_s / 86400
        data: dict[str, Any] = {
            "epoch": epoch.get("epoch"),
            "slot": epoch.get("absoluteSlot"),
            "slot_seconds": round(self.slot_s, 3),
            "epoch_days": round(epoch_days, 2),
            "epoch_progress": round(100 * epoch["slotIndex"] / epoch["slotsInEpoch"], 2),
            "epoch_hours_left": round(slots_left * self.slot_s / 3600, 1),
            "status": "not_found",
        }
        if found is None:
            return data
        group, acc = found
        identity = acc.get("nodePubkey")
        credits = acc.get("epochCredits") or []
        data.update(
            status="active" if group == "current" else "delinquent",
            identity=identity,
            stake=_sol(acc.get("activatedStake", 0)),
            commission=acc.get("commission"),
            last_vote=acc.get("lastVote"),
            root_slot=acc.get("rootSlot"),
            slots_behind=(epoch["absoluteSlot"] - acc["lastVote"]) if acc.get("lastVote") else None,
            # Since Alpenglow, epoch credits are the gross inflation reward in lamports.
            epoch_credits=(credits[-1][1] - credits[-1][2]) if credits else None,
            prev_epoch_credits=(credits[-2][1] - credits[-2][2]) if len(credits) > 1 else None,
        )
        # Optional parts: keep the main status even if these fail.
        try:
            data["identity_balance"] = _sol(await self.api.balance(identity))
        except SolanaApiError as err:
            _LOGGER.debug("Identity balance failed: %s", err)
        try:
            data["vote_balance"] = _sol(await self.api.balance(self.vote))
            if self._rent is None:
                size = await self.api.account_size(self.vote)
                if size:
                    self._rent = (size, await self.api.rent_exempt(size))
        except SolanaApiError as err:
            _LOGGER.debug("Vote account balance failed: %s", err)
        if data.get("vote_balance") is not None:
            rent = _sol(self._rent[1]) if self._rent else 0.0
            spare = max(0.0, data["vote_balance"] - rent)
            data["vote_rent_exempt"] = rent
            data["vat_sol"] = self.vat_sol
            data["vat_epochs_left"] = round(spare / self.vat_sol, 1) if self.vat_sol else None
            data["vat_days_left"] = round(spare / self.vat_sol * epoch_days, 1) if self.vat_sol else None
        try:
            prod = await self.api.block_production(identity)
        except SolanaApiError as err:
            _LOGGER.debug("Block production failed: %s", err)
            prod = None
        if prod:
            data["leader_slots"], data["blocks_produced"] = prod
            data["skip_rate"] = round(100 * (1 - prod[1] / prod[0]), 2) if prod[0] else None
        return data


class RewardsCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Rewards, economics and third-party insights (every hour)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: SolanaApi, status: StatusCoordinator) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} rewards", update_interval=REWARDS_UPDATE_INTERVAL)
        self.api = api
        self.status = status
        self.vote: str = entry.data[CONF_VOTE_ACCOUNT]
        self.extra: bool = entry.options.get(CONF_EXTRA_SOURCES, True)
        self.server_cost: float = float(entry.options.get(CONF_SERVER_COST, 0.0))

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            reward = await self.api.inflation_reward(self.vote)
        except SolanaApiError as err:
            raise UpdateFailed(str(err)) from err
        data: dict[str, Any] = {}
        if reward:
            data.update(reward_epoch=reward.get("epoch"), commission_reward=_sol(reward.get("amount", 0)))
        try:
            mev = await self.api.jito(self.vote)
        except SolanaApiError as err:
            _LOGGER.debug("Jito failed: %s", err)
            mev = []
        mev = sorted((m for m in mev if isinstance(m.get("mev_rewards"), int)), key=lambda m: m.get("epoch", 0), reverse=True)
        if mev:
            last = mev[0]
            data.update(
                mev_epoch=last.get("epoch"),
                mev_rewards=_sol(last["mev_rewards"]),
                mev_commission=(last.get("mev_commission_bps") or 0) / 100,
                mev_history={m["epoch"]: round(m["mev_rewards"] / LAMPORTS_PER_SOL, 4) for m in mev[:10]},
            )
        if self.server_cost:
            days = (self.status.data or {}).get("epoch_days") or 1.0
            data["server_cost_usd_per_epoch"] = round(self.server_cost * 12 / 365.25 * days, 2)
        if self.extra:
            await self._trillium(data)
            await self._stakewiz(data)
        return data

    async def _trillium(self, data: dict[str, Any]) -> None:
        """Per-epoch economics of closed epochs: income, VAT, stake by pool."""
        try:
            rows = await self.api.trillium(self.vote)
        except SolanaApiError as err:
            _LOGGER.debug("Trillium failed: %s", err)
            return
        rows.sort(key=lambda r: r["epoch"], reverse=True)
        history = {}
        for row in rows[:10]:
            econ = self._economics(row)
            if econ:
                history[row["epoch"]] = econ
        if not history:
            return
        epoch = next(iter(history))
        last, row = history[epoch], rows[0]
        vat = _num(row.get("vote_cost"))
        if vat:
            self.status.vat_sol = vat
        pools = {k: round(v, 1) for k, v in (row.get("stake_pools") or {}).items() if _num(v)}
        data.update(
            econ_epoch=epoch,
            net_income=last["net"],
            economics=last,
            net_history={e: h["net"] for e, h in history.items()},
            pool_stake=_num(row.get("total_from_stake_pools")),
            pools=dict(sorted(pools.items(), key=lambda kv: -kv[1])),
            apy_trillium=_num(row.get("delegator_total_apy")),
        )

    @staticmethod
    def _economics(row: dict[str, Any]) -> dict[str, float] | None:
        infl = _num(row.get("validator_inflation_reward"))
        if infl is None:
            return None
        block = _num(row.get("total_block_rewards_after_burn")) or 0.0
        mev = _num(row.get("mev_to_validator")) or 0.0
        vat = _num(row.get("vote_cost")) or DEFAULT_VAT_SOL
        return {
            "inflation_commission": round(infl, 4),
            "block_rewards": round(block, 4),
            "mev_commission": round(mev, 4),
            "vat": round(vat, 4),
            "net": round(infl + block + mev - vat, 4),
        }

    async def _stakewiz(self, data: dict[str, Any]) -> None:
        """Score, APY, version and next-epoch stake change."""
        try:
            wiz = await self.api.stakewiz(self.vote)
            stakes = await self.api.stakewiz_stakes(self.vote)
        except SolanaApiError as err:
            _LOGGER.debug("Stakewiz failed: %s", err)
            return
        if wiz:
            data.update(
                wiz_score=_num(wiz.get("wiz_score")),
                wiz_rank=wiz.get("rank"),
                apy=_num(wiz.get("total_apy")),
                apy_staking=_num(wiz.get("staking_apy")),
                apy_mev=_num(wiz.get("jito_apy")),
                version=wiz.get("version"),
                client=wiz.get("client"),
                version_valid=wiz.get("version_valid"),
                vote_success=_num(wiz.get("vote_success")),
                inclusion_success=_num(wiz.get("inclusion_success")),
                uptime=_num(wiz.get("uptime")),
                superminority=bool(wiz.get("superminority_penalty")),
                name=wiz.get("name"),
            )
        if stakes:
            act, deact = _num(stakes.get("activating_stake")) or 0.0, _num(stakes.get("deactivating_stake")) or 0.0
            data.update(
                stake_change=round(act - deact, 3),
                activating=round(act, 3),
                deactivating=round(deact, 3),
                activating_count=stakes.get("activating_count"),
                deactivating_count=stakes.get("deactivating_count"),
            )
        if data.get("apy") is None and data.get("apy_trillium") is not None:
            data["apy"] = data["apy_trillium"]
