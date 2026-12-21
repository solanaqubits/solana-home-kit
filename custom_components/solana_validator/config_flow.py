"""Config flow for Solana Validator."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SolanaApi, SolanaApiError
from .const import (
    CONF_COUNT_UNVERIFIED,
    CONF_ENTRY_TYPE,
    CONF_EXTRA_SOURCES,
    CONF_RPC_URL,
    CONF_SERVER_COST,
    CONF_VOTE_ACCOUNT,
    CONF_WALLET,
    DEFAULT_RPC_URL,
    DOMAIN,
    PUBKEY_RE,
    TYPE_VALIDATOR,
    TYPE_WALLET,
)


class SolanaValidatorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a validator vote account or a wallet, checked on-chain."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        if config_entry.data.get(CONF_ENTRY_TYPE) == TYPE_WALLET:
            return WalletOptionsFlow()
        return SolanaOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["validator", "wallet"])

    async def async_step_wallet(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            wallet = user_input[CONF_WALLET].strip()
            rpc = user_input.get(CONF_RPC_URL, DEFAULT_RPC_URL).strip() or DEFAULT_RPC_URL
            if not re.match(PUBKEY_RE, wallet):
                errors[CONF_WALLET] = "invalid_pubkey"
            elif not rpc.startswith(("https://", "http://")):
                errors[CONF_RPC_URL] = "invalid_url"
            else:
                await self.async_set_unique_id(f"wallet_{wallet}")
                self._abort_if_unique_id_configured()
                try:
                    await SolanaApi(async_get_clientsession(self.hass), rpc).balance(wallet)
                except SolanaApiError:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(
                        title=f"Wallet {wallet[:4]}…{wallet[-4:]}",
                        data={CONF_ENTRY_TYPE: TYPE_WALLET, CONF_WALLET: wallet, CONF_RPC_URL: rpc},
                    )
        schema = vol.Schema(
            {
                vol.Required(CONF_WALLET, default=(user_input or {}).get(CONF_WALLET, "")): str,
                vol.Optional(CONF_RPC_URL, default=(user_input or {}).get(CONF_RPC_URL, DEFAULT_RPC_URL)): str,
            }
        )
        return self.async_show_form(step_id="wallet", data_schema=schema, errors=errors)

    async def async_step_validator(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            vote = user_input[CONF_VOTE_ACCOUNT].strip()
            rpc = user_input.get(CONF_RPC_URL, DEFAULT_RPC_URL).strip() or DEFAULT_RPC_URL
            if not re.match(PUBKEY_RE, vote):
                errors[CONF_VOTE_ACCOUNT] = "invalid_pubkey"
            elif not rpc.startswith(("https://", "http://")):
                errors[CONF_RPC_URL] = "invalid_url"
            else:
                await self.async_set_unique_id(vote)
                self._abort_if_unique_id_configured()
                api = SolanaApi(async_get_clientsession(self.hass), rpc)
                try:
                    found = await api.vote_account(vote)
                except SolanaApiError:
                    errors["base"] = "cannot_connect"
                else:
                    if found is None:
                        errors[CONF_VOTE_ACCOUNT] = "not_found"
                    else:
                        title = f"Solana {vote[:4]}…{vote[-4:]}"
                        return self.async_create_entry(title=title, data={CONF_ENTRY_TYPE: TYPE_VALIDATOR, CONF_VOTE_ACCOUNT: vote, CONF_RPC_URL: rpc})
        schema = vol.Schema(
            {
                vol.Required(CONF_VOTE_ACCOUNT, default=(user_input or {}).get(CONF_VOTE_ACCOUNT, "")): str,
                vol.Optional(CONF_RPC_URL, default=(user_input or {}).get(CONF_RPC_URL, DEFAULT_RPC_URL)): str,
            }
        )
        return self.async_show_form(step_id="validator", data_schema=schema, errors=errors)


class SolanaOptionsFlow(OptionsFlow):
    """Optional third-party analytics and the server cost used for net income."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        opts = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(CONF_EXTRA_SOURCES, default=opts.get(CONF_EXTRA_SOURCES, True)): bool,
                vol.Required(CONF_SERVER_COST, default=opts.get(CONF_SERVER_COST, 0.0)): vol.All(vol.Coerce(float), vol.Range(min=0, max=100000)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)


class WalletOptionsFlow(OptionsFlow):
    """Whether unverified tokens count towards the total."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self.async_step_wallet(user_input)

    async def async_step_wallet(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        schema = vol.Schema(
            {vol.Required(CONF_COUNT_UNVERIFIED, default=self.config_entry.options.get(CONF_COUNT_UNVERIFIED, False)): bool}
        )
        return self.async_show_form(step_id="wallet", data_schema=schema)
