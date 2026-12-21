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
    CONF_VOTE_ACCOUNT,
    DOMAIN,
    LAMPORTS_PER_SOL,
    REWARDS_UPDATE_INTERVAL,
    SLOT_SECONDS,
    STATUS_UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class SolanaRuntime:
    """Objects stored on the config entry."""

    api: SolanaApi
    status: StatusCoordinator
    rewards: RewardsCoordinator


type SolanaConfigEntry = ConfigEntry[SolanaRuntime]


class StatusCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Epoch, vote state, identity balance and block production."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: SolanaApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} status", update_interval=STATUS_UPDATE_INTERVAL)
        self.api = api
        self.vote: str = entry.data[CONF_VOTE_ACCOUNT]

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            epoch = await self.api.epoch_info()
            found = await self.api.vote_account(self.vote)
        except SolanaApiError as err:
            raise UpdateFailed(str(err)) from err
        data: dict[str, Any] = {
            "epoch": epoch.get("epoch"),
            "slot": epoch.get("absoluteSlot"),
            "epoch_progress": round(100 * epoch["slotIndex"] / epoch["slotsInEpoch"], 2),
            "epoch_hours_left": round((epoch["slotsInEpoch"] - epoch["slotIndex"]) * SLOT_SECONDS / 3600, 1),
            "epochs_per_year": 365.25 * 86400 / (epoch["slotsInEpoch"] * SLOT_SECONDS),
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
            stake=acc.get("activatedStake", 0) / LAMPORTS_PER_SOL,
            commission=acc.get("commission"),
            last_vote=acc.get("lastVote"),
            root_slot=acc.get("rootSlot"),
            slots_behind=(epoch["absoluteSlot"] - acc["lastVote"]) if acc.get("lastVote") else None,
            epoch_credits=(credits[-1][1] - credits[-1][2]) if credits else None,
        )
        # Optional parts: keep the main status even if these fail.
        try:
            data["identity_balance"] = await self.api.balance(identity) / LAMPORTS_PER_SOL
        except SolanaApiError as err:
            _LOGGER.debug("Identity balance failed: %s", err)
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
    """Commission reward of the last epoch and Jito MEV."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: SolanaApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} rewards", update_interval=REWARDS_UPDATE_INTERVAL)
        self.api = api
        self.vote: str = entry.data[CONF_VOTE_ACCOUNT]

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            reward = await self.api.inflation_reward(self.vote)
        except SolanaApiError as err:
            raise UpdateFailed(str(err)) from err
        data: dict[str, Any] = {}
        if reward:
            data.update(
                reward_epoch=reward.get("epoch"),
                commission_reward=reward.get("amount", 0) / LAMPORTS_PER_SOL,
                vote_balance=(reward.get("postBalance") or 0) / LAMPORTS_PER_SOL,
            )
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
                mev_rewards=last["mev_rewards"] / LAMPORTS_PER_SOL,
                mev_commission=(last.get("mev_commission_bps") or 0) / 100,
                mev_history={m["epoch"]: round(m["mev_rewards"] / LAMPORTS_PER_SOL, 4) for m in mev[:10]},
            )
        return data
