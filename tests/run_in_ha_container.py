# Detached HA core test for the solana_validator custom integration. Fake API, no network, real HA running untouched.
# Run: docker cp custom_components into /tmp/svtest, then `docker compose exec -T homeassistant python - < tests/run_in_ha_container.py`
import asyncio, sys, tempfile, shutil, os
from unittest.mock import patch
from homeassistant.core import HomeAssistant
from homeassistant import loader, config_entries
from homeassistant.helpers import entity_registry as er, device_registry as dr, issue_registry as ir, translation
from homeassistant.setup import async_setup_component
from homeassistant.data_entry_flow import FlowResultType

VOTE = 'Vote111111111111111111111111111111111111111'
NODE = 'Node111111111111111111111111111111111111111'
state = {'group': 'current', 'down': False, 'jito_down': False}


async def main(cfg):
    sys.path.insert(0, cfg)
    h = HomeAssistant(cfg)
    h.config.skip_pip = True
    await h.config.async_set_time_zone('Europe/Kyiv')
    loader.async_setup(h)
    h.config_entries = config_entries.ConfigEntries(h, {})
    from homeassistant import bootstrap
    assert await bootstrap.async_load_base_functionality(h)
    from custom_components.solana_validator import api as A
    from custom_components.solana_validator.const import DOMAIN

    async def epoch_info(self):
        if state['down']: raise A.SolanaApiError('down')
        return {'absoluteSlot': 300000500, 'epoch': 700, 'slotIndex': 216000, 'slotsInEpoch': 432000}
    async def vote_account(self, v):
        if state['down']: raise A.SolanaApiError('down')
        if v != VOTE: return None
        return state['group'], {'votePubkey': VOTE, 'nodePubkey': NODE, 'activatedStake': 100061 * 10**9, 'commission': 5,
                                'lastVote': 300000480, 'rootSlot': 300000449, 'epochCredits': [[699, 1000, 500], [700, 9000, 1000]]}
    async def balance(self, p): assert p == NODE; return 5_500_000_000
    async def block_production(self, i): assert i == NODE; return (40, 39)
    async def inflation_reward(self, v): return {'amount': 742377113, 'epoch': 699, 'postBalance': 7268800839}
    async def jito(self, v):
        if state['jito_down']: raise A.SolanaApiError('jito down')
        return [{'epoch': 699, 'mev_rewards': 134144030, 'mev_commission_bps': 0}, {'epoch': 700, 'mev_rewards': 169012737, 'mev_commission_bps': 0}]

    import custom_components.solana_validator as I, custom_components.solana_validator.config_flow as CF
    with patch.object(I, 'async_get_clientsession', lambda hass: None), patch.object(CF, 'async_get_clientsession', lambda hass: None), patch.multiple(A.SolanaApi, epoch_info=epoch_info, vote_account=vote_account, balance=balance,
                        block_production=block_production, inflation_reward=inflation_reward, jito=jito):
        fl = h.config_entries.flow
        r = await fl.async_init(DOMAIN, context={'source': 'user'}); assert r['type'] == FlowResultType.FORM
        r = await fl.async_configure(r['flow_id'], {'vote_account': 'bad key', 'rpc_url': 'https://api.mainnet-beta.solana.com'})
        assert r['errors'] == {'vote_account': 'invalid_pubkey'}, r
        r = await fl.async_configure(r['flow_id'], {'vote_account': 'X' * 43, 'rpc_url': 'https://api.mainnet-beta.solana.com'})
        assert r['errors'] == {'vote_account': 'not_found'}, r
        state['down'] = True
        r = await fl.async_configure(r['flow_id'], {'vote_account': VOTE, 'rpc_url': 'https://api.mainnet-beta.solana.com'})
        assert r['errors'] == {'base': 'cannot_connect'}, r
        state['down'] = False
        r = await fl.async_configure(r['flow_id'], {'vote_account': VOTE, 'rpc_url': 'https://api.mainnet-beta.solana.com'})
        assert r['type'] == FlowResultType.CREATE_ENTRY, r
        await h.async_block_till_done()
        entry = h.config_entries.async_entries(DOMAIN)[0]
        assert entry.state is config_entries.ConfigEntryState.LOADED, entry.state
        reg = er.async_get(h)
        ents = {e.unique_id.split('_', 1)[1]: e.entity_id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
        print(sorted(ents.items()))
        st = lambda k: h.states.get(ents[k])
        print({k: (st(k).state, dict(st(k).attributes).get('unit_of_measurement')) for k in ents})
        assert st('status').state == 'active' and st('delinquent').state == 'off'
        assert float(st('stake').state) == 100061 and st('commission').state == '5'
        assert st('slots_behind').state == '20' and st('epoch_credits').state == '8000'
        assert float(st('identity_balance').state) == 5.5 and st('identity_balance').attributes['days_of_votes_left'] == 5.0
        assert float(st('skip_rate').state) == 2.5 and st('skip_rate').attributes['leader_slots'] == 40
        assert st('epoch').state == '700' and float(st('epoch_progress').state) == 50.0
        assert abs(float(st('commission_reward').state) - 0.742377113) < 1e-9 and st('commission_reward').attributes['epoch'] == 699
        assert abs(float(st('mev_rewards').state) - 0.169012737) < 1e-9 and st('mev_rewards').attributes['epoch'] == 700
        assert st('mev_commission').state == '0.0'
        dev = dr.async_entries_for_config_entry(dr.async_get(h), entry.entry_id)[0]; assert (DOMAIN, VOTE) in dev.identifiers and dev.configuration_url.endswith(VOTE)
        # duplicate entry is rejected
        r = await fl.async_init(DOMAIN, context={'source': 'user'})
        r = await fl.async_configure(r['flow_id'], {'vote_account': VOTE, 'rpc_url': 'https://api.mainnet-beta.solana.com'})
        assert r['type'] == FlowResultType.ABORT and r['reason'] == 'already_configured', r
        # delinquent
        state['group'] = 'delinquent'; await entry.runtime_data.status.async_refresh(); await h.async_block_till_done()
        assert st('status').state == 'delinquent' and st('delinquent').state == 'on'
        # RPC down -> unavailable, not zeros
        state['down'] = True; await entry.runtime_data.status.async_refresh(); await h.async_block_till_done()
        assert st('status').state == 'unavailable' and st('stake').state == 'unavailable'
        state.update(down=False, group='current', jito_down=True)
        await entry.runtime_data.status.async_refresh(); await entry.runtime_data.rewards.async_refresh(); await h.async_block_till_done()
        assert st('status').state == 'active' and st('mev_rewards').state == 'unknown' and float(st('commission_reward').state) > 0
        # diagnostics redact keys
        from custom_components.solana_validator.diagnostics import async_get_config_entry_diagnostics
        d = await async_get_config_entry_diagnostics(h, entry)
        assert VOTE not in str(d) and NODE not in str(d), d
        # translations load (ru)
        tr = await translation.async_get_translations(h, 'ru', 'entity', [DOMAIN])
        assert tr[f'component.{DOMAIN}.entity.sensor.status.state.delinquent'] == 'Отстаёт'
        assert await h.config_entries.async_unload(entry.entry_id)
    print('solana_validator integration checks OK')
    await h.async_stop(force=True)


cfg = '/tmp/svtest'
asyncio.run(main(cfg))
