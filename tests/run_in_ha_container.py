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
state = {'group': 'current', 'down': False, 'jito_down': False, 'extra_down': False}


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
                                'lastVote': 300000480, 'rootSlot': 300000449, 'epochCredits': [[699, 10**12 + 14847542164, 10**12], [700, 10**12 + 14847542164 + 7 * 10**9, 10**12 + 14847542164]]}
    async def balance(self, p): assert p in (NODE, VOTE); return 5_500_000_000 if p == NODE else 2_410_016_751
    async def slot_seconds(self): return 0.2
    async def account_size(self, p): assert p == VOTE; return 3762
    async def rent_exempt(self, n): assert n == 3762; return 10_016_751
    async def trillium(self, v):
        if state['extra_down']: raise A.SolanaApiError('trillium down')
        return [{'epoch': 698, 'validator_inflation_reward': 0.7, 'total_block_rewards_after_burn': 0.5, 'mev_to_validator': 0.0, 'vote_cost': 0.8},
                {'epoch': 699, 'validator_inflation_reward': 0.74238, 'total_block_rewards_after_burn': 0.61984, 'mev_to_validator': 0.0, 'vote_cost': 0.8,
                 'stake_pools': {'FOUNDATION': 52820.6, 'JITO': 22045.3, 'MRGNFI': 0.0}, 'total_from_stake_pools': 74865.9, 'delegator_total_apy': 4.8}]
    async def stakewiz(self, v):
        if state['extra_down']: raise A.SolanaApiError('stakewiz down')
        return {'wiz_score': 73.03, 'rank': 277, 'total_apy': 4.95, 'staking_apy': 4.9, 'jito_apy': 0.05, 'version': '4.5.1', 'client': 'AgaveBam',
                'version_valid': True, 'vote_success': 99.98, 'inclusion_success': 99.95, 'uptime': 99.94, 'superminority_penalty': 0}
    async def stakewiz_stakes(self, v): return {'activating_stake': None, 'activating_count': 0, 'deactivating_stake': '270.617141178', 'deactivating_count': 4}
    async def block_production(self, i): assert i == NODE; return (40, 39)
    async def inflation_reward(self, v): return {'amount': 742377113, 'epoch': 699, 'postBalance': 7268800839}
    async def jito(self, v):
        if state['jito_down']: raise A.SolanaApiError('jito down')
        return [{'epoch': 699, 'mev_rewards': 134144030, 'mev_commission_bps': 0}, {'epoch': 700, 'mev_rewards': 169012737, 'mev_commission_bps': 0}]

    import custom_components.solana_validator as I, custom_components.solana_validator.config_flow as CF
    with patch.object(I, 'async_get_clientsession', lambda hass: None), patch.object(CF, 'async_get_clientsession', lambda hass: None), patch.multiple(A.SolanaApi, epoch_info=epoch_info, vote_account=vote_account, balance=balance,
                        block_production=block_production, inflation_reward=inflation_reward, jito=jito, slot_seconds=slot_seconds,
                        account_size=account_size, rent_exempt=rent_exempt, trillium=trillium, stakewiz=stakewiz, stakewiz_stakes=stakewiz_stakes):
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
        assert st('slots_behind').state == '20' and st('epoch_credits').state == str(7 * 10**9)
        assert float(st('identity_balance').state) == 5.5 and float(st('epoch_rewards_gross').state) == 7.0
        assert abs(st('epoch_rewards_gross').attributes['previous_epoch'] - 14.8475) < 1e-3
        # Alpenglow: epoch = 432000 slots x 0.2 s = 1 day; VAT 0.8 SOL/epoch from the vote account above rent-exempt minimum
        assert float(st('epoch_time_left').state) == 12.0 and st('epoch_time_left').attributes['epoch_days'] == 1.0
        assert abs(float(st('vote_balance').state) - 2.410016751) < 1e-9 and st('vat_runway').attributes['epochs'] == 3.0
        assert float(st('vat_runway').state) == 3.0 and st('vat_low').state == 'off'
        assert float(st('skip_rate').state) == 2.5 and st('skip_rate').attributes['leader_slots'] == 40
        assert st('epoch').state == '700' and float(st('epoch_progress').state) == 50.0
        assert abs(float(st('commission_reward').state) - 0.742377113) < 1e-9 and st('commission_reward').attributes['epoch'] == 699
        assert abs(float(st('mev_rewards').state) - 0.169012737) < 1e-9 and st('mev_rewards').attributes['epoch'] == 700
        assert st('mev_commission').state == '0.0'
        net = st('net_income'); assert abs(float(net.state) - 0.5622) < 1e-9, net
        assert net.attributes['epoch'] == 699 and net.attributes['vat'] == 0.8 and net.attributes['history'] == {699: 0.5622, 698: 0.4}
        assert float(st('apy').state) == 4.95 and float(st('wiz_score').state) == 73.03 and st('wiz_score').attributes['rank'] == 277
        assert abs(float(st('stake_change').state) + 270.617) < 1e-9 and st('stake_change').attributes['deactivating_count'] == 4
        assert list(st('pool_stake').attributes['pools']) == ['FOUNDATION', 'JITO'] and st('version').state == '4.5.1'
        assert float(st('vote_success').state) == 99.98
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
        # low VAT balance -> problem
        orig = A.SolanaApi.balance
        async def low(self, p): return 5_500_000_000 if p == NODE else 1_000_000_000
        with patch.object(A.SolanaApi, 'balance', low):
            await entry.runtime_data.status.async_refresh(); await h.async_block_till_done()
        assert st('vat_low').state == 'on', st('vat_low')
        # third-party sources down -> their sensors unknown, core keeps working
        state['extra_down'] = True; await entry.runtime_data.rewards.async_refresh(); await h.async_block_till_done()
        assert st('net_income').state == 'unknown' and st('apy').state == 'unknown' and float(st('commission_reward').state) > 0
        state['extra_down'] = False
        # options: turn extra sources off -> reload without those sensors
        r = await h.config_entries.options.async_init(entry.entry_id); assert r['type'] == FlowResultType.FORM, r
        r = await h.config_entries.options.async_configure(r['flow_id'], {'extra_sources': False, 'server_cost_usd_month': 30.44}); assert r['type'] == FlowResultType.CREATE_ENTRY
        await h.async_block_till_done()
        assert entry.state is config_entries.ConfigEntryState.LOADED and entry.runtime_data.rewards.extra is False
        assert entry.runtime_data.rewards.data['server_cost_usd_per_epoch'] == 1.0, entry.runtime_data.rewards.data
        assert h.states.get(ents['net_income']) is None or h.states.get(ents['net_income']).state == 'unavailable'
        assert st('status').state == 'active'
        # read-only RPC websocket command for dashboards
        from custom_components.solana_validator import websocket as WS
        import voluptuous as vol
        calls = []
        async def fake_rpc(self, method, params=None): calls.append(method); return {'value': 1000000000}
        class Conn:
            def __init__(self): self.out = []
            def send_result(self, i, r): self.out.append(('ok', r))
            def send_error(self, i, code, m): self.out.append(('err', code))
            def async_handle_exception(self, msg, err): self.out.append(('exc', repr(err)))
        schema = vol.Schema(WS.ws_rpc._ws_schema, extra=vol.ALLOW_EXTRA)
        for bad in ({'id': 1, 'type': 'solana_validator/rpc', 'method': 'sendTransaction', 'params': []}, {'id': 1, 'type': 'solana_validator/rpc', 'method': 'requestAirdrop'}):
            try: schema(bad); raise AssertionError('write method accepted')
            except vol.Invalid: pass
        with patch.object(A.SolanaApi, 'rpc', fake_rpc):
            c = Conn(); WS.ws_rpc(h, c, schema({'id': 2, 'type': 'solana_validator/rpc', 'method': 'getStakeMinimumDelegation'})); await h.async_block_till_done()
            assert c.out == [('ok', {'value': 1000000000})], c.out
            c = Conn(); WS.ws_rpc(h, c, schema({'id': 3, 'type': 'solana_validator/rpc', 'method': 'getVoteAccounts', 'params': []})); await h.async_block_till_done()
            assert c.out == [('err', 'invalid_format')] and calls == ['getStakeMinimumDelegation'], (c.out, calls)
            c = Conn(); WS.ws_rpc(h, c, schema({'id': 4, 'type': 'solana_validator/rpc', 'method': 'getVoteAccounts', 'params': [{'votePubkey': VOTE}]})); await h.async_block_till_done()
            assert c.out[0][0] == 'ok' and calls[-1] == 'getVoteAccounts'
            STK = 'Stake11111111111111111111111111111111111111'
            good = [STK, {'encoding': 'jsonParsed', 'filters': [{'dataSize': 200}, {'memcmp': {'offset': 44, 'bytes': VOTE}}]}]
            c = Conn(); WS.ws_rpc(h, c, schema({'id': 5, 'type': 'solana_validator/rpc', 'method': 'getProgramAccounts', 'params': good})); await h.async_block_till_done()
            assert c.out[0][0] == 'ok' and calls[-1] == 'getProgramAccounts', c.out
            for bad in ([STK, {'encoding': 'jsonParsed', 'filters': [{'dataSize': 200}]}],
                        ['TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA', good[1]],
                        [STK, {'encoding': 'base64', 'filters': good[1]['filters']}],
                        [STK, {'encoding': 'jsonParsed', 'filters': [{'dataSize': 200}, {'memcmp': {'offset': 124, 'bytes': VOTE}}]}]):
                n = len(calls); c = Conn(); WS.ws_rpc(h, c, schema({'id': 6, 'type': 'solana_validator/rpc', 'method': 'getProgramAccounts', 'params': bad})); await h.async_block_till_done()
                assert c.out == [('err', 'invalid_format')] and len(calls) == n, (bad, c.out)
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
