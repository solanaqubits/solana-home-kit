"""Constants for the Solana Validator integration."""

from datetime import timedelta

DOMAIN = "solana_validator"

CONF_VOTE_ACCOUNT = "vote_account"
CONF_RPC_URL = "rpc_url"
CONF_EXTRA_SOURCES = "extra_sources"
CONF_SERVER_COST = "server_cost_usd_month"
# Entry types: a validator vote account (default, also for entries made before 0.4)
# or a wallet whose portfolio is tracked.
CONF_ENTRY_TYPE = "entry_type"
TYPE_VALIDATOR = "validator"
TYPE_WALLET = "wallet"
CONF_WALLET = "wallet"
CONF_COUNT_UNVERIFIED = "count_unverified"

DEFAULT_RPC_URL = "https://api.mainnet-beta.solana.com"
JITO_URL = "https://kobe.mainnet.jito.network/api/v1/validators/{vote}"
# Optional public analytics (no key). Used only when "extra_sources" is on.
STAKEWIZ_URL = "https://api.stakewiz.com/validator/{vote}"
STAKEWIZ_STAKES_URL = "https://api.stakewiz.com/validator_epoch_stakes/{vote}"
TRILLIUM_URL = "https://api.trillium.so/validator_rewards/{vote}"

# Jupiter public APIs (no key): prices and token metadata. They receive only mints.
JUP_PRICE_URL = "https://lite-api.jup.ag/price/v3?ids={ids}"
JUP_TOKENS_URL = "https://lite-api.jup.ag/tokens/v2/search?query={ids}"
JUP_PRICE_BATCH = 50
JUP_TOKENS_BATCH = 20

SOL_MINT = "So11111111111111111111111111111111111111112"
STAKE_PROGRAM = "Stake11111111111111111111111111111111111111"
TOKEN_PROGRAMS = ("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
U64_MAX = 18446744073709551615
TOP_HOLDINGS = 20

DASHBOARD_URL = "https://svt.one/dashboard/{vote}"

STATUS_UPDATE_INTERVAL = timedelta(minutes=5)
REWARDS_UPDATE_INTERVAL = timedelta(hours=1)
WALLET_UPDATE_INTERVAL = timedelta(minutes=15)

LAMPORTS_PER_SOL = 1_000_000_000
# Used until the first performance sample arrives (Alpenglow slots are ~0.2 s).
DEFAULT_SLOT_SECONDS = 0.4
# Validator Admission Ticket under Alpenglow (SIMD-0357): burned from the vote
# account every epoch. Trillium reports the live value when extra sources are on.
DEFAULT_VAT_SOL = 0.8
LOW_VAT_EPOCHS = 3

PUBKEY_RE = r"^[1-9A-HJ-NP-Za-km-z]{32,44}$"
