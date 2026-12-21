"""Constants for the Solana Validator integration."""

from datetime import timedelta

DOMAIN = "solana_validator"

CONF_VOTE_ACCOUNT = "vote_account"
CONF_RPC_URL = "rpc_url"

DEFAULT_RPC_URL = "https://api.mainnet-beta.solana.com"
JITO_URL = "https://kobe.mainnet.jito.network/api/v1/validators/{vote}"
DASHBOARD_URL = "https://svt.one/dashboard/{vote}"

STATUS_UPDATE_INTERVAL = timedelta(minutes=5)
REWARDS_UPDATE_INTERVAL = timedelta(hours=1)

LAMPORTS_PER_SOL = 1_000_000_000
SLOT_SECONDS = 0.4
# Rough cost of voting per day (one vote tx per slot, 5000 lamports each).
VOTE_COST_SOL_PER_DAY = 1.1

PUBKEY_RE = r"^[1-9A-HJ-NP-Za-km-z]{32,44}$"
