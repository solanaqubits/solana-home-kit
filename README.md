<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/solana_home_kit/brand/dark_logo.png">
  <img alt="Solana Home Kit" src="custom_components/solana_home_kit/brand/logo.png" height="96">
</picture>

# Solana Home Kit

Solana for smart-home platforms, read-only and keyless.

## Supported platforms

| Platform | Status | Folder |
|---|---|---|
| Home Assistant 2025.1+ (HACS or manual) | ✅ available | `custom_components/solana_home_kit` |
| Homey | planned | |
| ioBroker | planned | |
| openHAB | planned | |

## Home Assistant

Solana in your Home Assistant:
- **validator monitoring** by its public vote account: health, rewards, costs (Alpenglow VAT), stake by pool, alerts;
- **wallet portfolios** for any number of public addresses: SOL, native stakes and tokens in USD, with history;
- **read-only websocket commands** for dashboards, for example a staking form where the user's own browser wallet signs.

No private keys, no API keys. Integration domain: `solana_home_kit` (it was `solana_validator` before 0.5.0; see *Upgrading from 0.4* below).

> **Monitoring only.** This integration does not run, install or manage a validator node, and it never touches validator keys.
> It watches an existing validator from the outside, using public on-chain data, so you can see its health and rewards in Home Assistant
> and build alerts and automations on top of it.

Data sources (all public, read-only):
- **Solana JSON-RPC**: `getEpochInfo`, `getVoteAccounts`, `getBalance`, `getAccountInfo`, `getMinimumBalanceForRentExemption`, `getBlockProduction`, `getInflationReward`, `getRecentPerformanceSamples`. Public mainnet RPC by default; use your own RPC to avoid rate limits.
- **Jito Kobe API** (`/api/v1/validators/{vote}`) for MEV tips.
- Optional, on by default, can be turned off in the integration options:
  - [Stakewiz](https://stakewiz.com) API for score, rank, staker APY, version, vote success and next-epoch stake changes;
  - [Trillium](https://trillium.so) API for per-epoch economics (block rewards, VAT) and stake by pool.

  These services receive only the public vote account. Thanks to both projects for their open APIs.
- **Jupiter** public APIs (`lite-api.jup.ag`, no key) for token prices and names in wallet portfolios. Only token mints are sent, never the wallet address.

## Built for Alpenglow

Since Alpenglow went live on mainnet (epoch 1064, October 2026), voting no longer costs per-vote transaction fees. Instead, each validator pays a **Validator Admission Ticket (VAT)** of 0.8 SOL per epoch. The VAT is burned from the **vote account**; if the account cannot pay, the validator sits out the next epoch.

Two other changes matter for monitoring:
- **Epoch credits** are now the gross inflation reward in lamports, so the raw number grows with stake. The integration shows it in SOL.
- **Slots are about 0.2 s**, so an epoch lasts roughly a day. The time left is computed from the measured slot time.

References: [Alpenglow](https://solana.com/upgrades/alpenglow), [BLS keys and VAT](https://solana.com/upgrades/bls-pubkey-vat).

## Entities (one device per vote account)

Every 5 minutes, from RPC:

| Entity | Unit | Notes |
|---|---|---|
| Status | enum | `active` / `delinquent` / `not_found` |
| Delinquent | binary (problem) | |
| Low VAT balance | binary (problem) | On when the vote account covers fewer than 3 epochs of VAT |
| Active stake | SOL | |
| Commission | % | |
| Vote lag | slots | Attributes: `last_vote`, `root_slot` |
| Gross inflation rewards (this epoch) | SOL | From epoch credits; attribute: `previous_epoch` |
| Vote account balance | SOL | Attributes: `rent_exempt`, `vat_per_epoch` |
| VAT runway | days | Balance above the rent-exempt minimum ÷ VAT; attribute: `epochs` |
| Identity balance | SOL | The identity collects block fees |
| Skip rate | % | Attributes: `leader_slots`, `blocks_produced` |
| Epoch, epoch progress, epoch time left, epoch credits (raw) | diagnostic | Attributes: `slot_seconds`, `epoch_days` |

Every hour, rewards and insights:

| Entity | Unit | Source |
|---|---|---|
| Commission reward (last epoch) | SOL | RPC |
| MEV rewards (Jito) and MEV commission | SOL, % | Jito; attribute: `history` |
| Net income (last epoch) | SOL | Trillium: inflation commission + block rewards + MEV commission − VAT. Attributes show each part and a 10-epoch `history` |
| Staker APY | % | Stakewiz, or Trillium as a fallback |
| Stake change next epoch | SOL | Stakewiz: activating − deactivating stake, with counts |
| Stake from pools | SOL | Trillium; attribute: `pools` (Foundation, Jito, JPool, …) |
| Stakewiz score | — | Attributes: `rank`, `superminority` |
| Vote success | % | Stakewiz; attributes: `inclusion_success`, `uptime` |
| Node version | diagnostic | Stakewiz; attributes: `client`, `version_valid` |

**Options** (*Settings → Devices & services → Solana Home Kit → Configure*):
- turn the Stakewiz/Trillium sources on or off;
- set a monthly **server cost in USD**. The net income sensor then gets a `server_cost_usd_per_epoch` attribute, so a dashboard can show profit after hosting.

**Failures.** When the RPC is unreachable, status entities become `unavailable`, never zeros. If Jito, Stakewiz or Trillium fail, only their entities are blank.

## Wallet portfolio (0.4)

*Add integration → Solana Home Kit → Wallet portfolio*, then paste a public wallet address. Add as many wallets as you like (*Settings → Devices & services → Solana Home Kit → Add entry*); each one is a device with four sensors, updated every 15 minutes:

| Sensor | Unit | What it shows |
|---|---|---|
| Portfolio value | USD | SOL + staked SOL + counted tokens. Attributes: `total_sol`, `change_24h_usd`, `change_24h_pct`, `sol_price`, `allocation` |
| SOL balance | SOL | Native SOL in the wallet |
| Staked SOL | SOL | All native stake accounts the wallet can withdraw. Attributes: `accounts`, `validators`, `active`, `activating`, `deactivating`, `inactive` |
| Tokens value | USD | SPL and Token-2022 tokens. Attributes: `token_count`, `nft_count`, `unpriced_count`, `unverified_count`, `unverified_usd`, `holdings` (top 20) |

All four have `state_class: measurement`, so Home Assistant keeps long-term statistics and history graphs. The `holdings` and `allocation` lists are not written to the database.

**Spam tokens.** Airdropped spam often has a fake price. By default only tokens marked verified by Jupiter count towards the total; the rest are listed with their value but left out. Turn on *Count unverified tokens* in the wallet's options to include them. NFTs (amount 1, no decimals) are counted but not valued.

Not yet included: DeFi positions (lending, LP, perps) and liquid-staking pool details beyond the LST token itself.

### Staking panel (read-only RPC for dashboards)

The public Solana RPC refuses requests from browser pages. For dashboards, the integration therefore offers the websocket command `solana_home_kit/rpc`, which uses the configured RPC. It runs only for authenticated Home Assistant users and allows only these read methods:
- `getVoteAccounts`, only with a `votePubkey` filter;
- `getStakeMinimumDelegation`, `getMinimumBalanceForRentExemption`, `getBalance`;
- `getLatestBlockhash`, `getEpochInfo`, `getSignatureStatuses`;
- `getProgramAccounts`, only for listing the stake accounts of one wallet (stake program, `jsonParsed`, `dataSize` 200, `memcmp` on the staker or withdrawer offset);
- `getTokenAccountsByOwner`, only for the Token and Token-2022 programs with `jsonParsed`.

A second command, `solana_home_kit/portfolio` with `address`, returns the same portfolio data as the wallet sensors for any public address, without saving it. A dashboard can use it to show the wallet the user has just connected.

This is enough for a staking form where the user picks any validator, sees their stake accounts and can unstake or withdraw; the user's own browser wallet signs and sends every transaction. Home Assistant never signs or sends anything.

### Example automation

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.solana_xxxx_low_vat_balance
    to: "on"
actions:
  - action: notify.notify
    data:
      message: "Top up the vote account: VAT is covered for less than 3 epochs."
```

## Install

**HACS:** HACS → ⋮ → Custom repositories → `https://github.com/solanaqubits/solana-home-kit` (type Integration) → install → restart Home Assistant.

**Manual:**
Copy `custom_components/solana_home_kit` into `<config>/custom_components/`, restart Home Assistant, then *Settings → Devices & services → Add integration → Solana Home Kit* and enter the vote account.

## Upgrading from 0.4

0.5.0 renames the domain from `solana_validator` to `solana_home_kit`. Delete `custom_components/solana_validator`, install the new folder, restart, and add your validator and wallets again. History of the old entities is not carried over.

## Brand

The icon and logo are original artwork of this project (a house with a rising line), drawn in the Solana palette. They do not contain the Solana logomark or Home Assistant branding. Sources: `brand-src/*.svg`. Home Assistant 2026.3+ shows them from `custom_components/solana_home_kit/brand/`.

Solana Home Kit is an independent community project, not affiliated with or endorsed by the Solana Foundation or Home Assistant.

## Tests

`tests/run_in_ha_container.py` runs a detached Home Assistant core with a fake API. It covers config flow errors, duplicate abort, all entities, delinquent, low VAT, RPC/Jito/Stakewiz/Trillium outages, the options flow, the read-only RPC command, diagnostics redaction and translations, and the wallet portfolio (prices, spam filter, NFTs, stake states, metadata cache, options, portfolio command):

```
docker exec homeassistant mkdir -p /tmp/svtest/custom_components
docker cp custom_components/solana_home_kit homeassistant:/tmp/svtest/custom_components/
docker exec -i homeassistant python - < tests/run_in_ha_container.py
```

Status: 0.5.0 (early). MIT licence. Translations: English, Russian.

## Not in scope

Running a node, key management, voting, or signing any transaction. Home Assistant only reads public data; staking from a dashboard is signed by the user's own browser wallet.

## Ideas

- A ready-made Lovelace card for the dashboard;
- alert blueprints;
- rank by stake;
- leader schedule (next leader slots);
- several RPCs with failover.
