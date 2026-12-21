"""Constants for the Solana Validator integration."""

from datetime import timedelta

DOMAIN = "solana_validator"

CONF_VOTE_ACCOUNT = "vote_account"
CONF_RPC_URL = "rpc_url"
CONF_EXTRA_SOURCES = "extra_sources"
CONF_SERVER_COST = "server_cost_usd_month"

DEFAULT_RPC_URL = "https://api.mainnet-beta.solana.com"
JITO_URL = "https://kobe.mainnet.jito.network/api/v1/validators/{vote}"
# Optional public analytics (no key). Used only when "extra_sources" is on.
STAKEWIZ_URL = "https://api.stakewiz.com/validator/{vote}"
STAKEWIZ_STAKES_URL = "https://api.stakewiz.com/validator_epoch_stakes/{vote}"
TRILLIUM_URL = "https://api.trillium.so/validator_rewards/{vote}"

DASHBOARD_URL = "https://svt.one/dashboard/{vote}"

STATUS_UPDATE_INTERVAL = timedelta(minutes=5)
REWARDS_UPDATE_INTERVAL = timedelta(hours=1)

LAMPORTS_PER_SOL = 1_000_000_000
# Used until the first performance sample arrives (Alpenglow slots are ~0.2 s).
DEFAULT_SLOT_SECONDS = 0.4
# Validator Admission Ticket under Alpenglow (SIMD-0357): burned from the vote
# account every epoch. Trillium reports the live value when extra sources are on.
DEFAULT_VAT_SOL = 0.8
LOW_VAT_EPOCHS = 3

PUBKEY_RE = r"^[1-9A-HJ-NP-Za-km-z]{32,44}$"
