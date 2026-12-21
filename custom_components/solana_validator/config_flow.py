"""Config flow for Solana Validator."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SolanaApi, SolanaApiError
from .const import CONF_RPC_URL, CONF_VOTE_ACCOUNT, DEFAULT_RPC_URL, DOMAIN, PUBKEY_RE


class SolanaValidatorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for a vote account and check it on-chain."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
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
                        return self.async_create_entry(title=title, data={CONF_VOTE_ACCOUNT: vote, CONF_RPC_URL: rpc})
        schema = vol.Schema(
            {
                vol.Required(CONF_VOTE_ACCOUNT, default=(user_input or {}).get(CONF_VOTE_ACCOUNT, "")): str,
                vol.Optional(CONF_RPC_URL, default=(user_input or {}).get(CONF_RPC_URL, DEFAULT_RPC_URL)): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
