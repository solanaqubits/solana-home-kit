# Solana Validator for Home Assistant

Read-only monitoring of a Solana validator by its **public vote account**. No private keys, no wallets, no API keys.

> **Monitoring only.** This integration does not run, install or manage a validator node, and it never touches validator keys.
> It watches an existing validator from the outside, using public on-chain data, so you can see its health and rewards in Home Assistant
> and build alerts and automations on top of it.

Data sources (public):
- Solana JSON-RPC (`getEpochInfo`, `getVoteAccounts`, `getBalance`, `getBlockProduction`, `getInflationReward`), public mainnet RPC by default — use your own RPC to avoid rate limits;
- Jito Kobe API (`/api/v1/validators/{vote}`) for MEV rewards.

## Entities (per vote account, one device)

| Entity | Unit | Update |
|---|---|---|
| Status (`active` / `delinquent` / `not_found`) | enum | 5 min |
| Delinquent (problem) | binary | 5 min |
| Active stake | SOL | 5 min |
| Commission | % | 5 min |
| Vote lag (slots behind tip; attrs last_vote, root_slot) | slots | 5 min |
| Epoch credits (current epoch) | — | 5 min |
| Identity balance (attr days_of_votes_left ≈ balance / 1.1 SOL per day) | SOL | 5 min |
| Skip rate (attrs leader_slots, blocks_produced; current epoch) | % | 5 min |
| Epoch, epoch progress, epoch time left (diagnostic) | —, %, h | 5 min |
| Commission reward, last epoch (attr epoch) | SOL | 1 h |
| Vote account balance | SOL | 1 h |
| MEV rewards (Jito), last epoch (attrs epoch, history) | SOL | 1 h |
| MEV commission | % | 1 h |

When the RPC is unreachable the status entities become `unavailable` (never zeros). Jito failures only blank the MEV entities.

## Install

**HACS:** HACS → ⋮ → Custom repositories → `https://github.com/solanaqubits/ha-solana-validator` (type Integration) → install → restart Home Assistant.

**Manual:**
Copy `custom_components/solana_validator` into `<config>/custom_components/`, restart Home Assistant, then *Settings → Devices & services → Add integration → Solana Validator* and enter the vote account.

## Tests

`tests/run_in_ha_container.py` runs a detached Home Assistant core with a fake API (config flow errors, duplicate abort, entities, delinquent, RPC down, Jito down, diagnostics redaction, ru translations):

```
docker exec homeassistant mkdir -p /tmp/svtest/custom_components
docker cp custom_components/solana_validator homeassistant:/tmp/svtest/custom_components/
docker exec -i homeassistant python - < tests/run_in_ha_container.py
```

Status: 0.1.0 (early). MIT licence.

## Not in scope

Running a node, key management, voting, stake operations or any transaction. Use your validator tooling for that.

## Ideas

Estimated staker APY, rank by stake/credits, stake changes per epoch (activating/deactivating), version of the node (gossip), alerts blueprints.
