"""Owner-written AI preflight on real typed and reverse purchase origins."""
import asyncio

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()
import ai_support
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_ai_catalog_legacy import catalog
from tests.integration.test_composite_telegram_renewal_parent_guards import (
    _db_templates, _setup_env, _mark_composite, BUYER,
)


@pytest.mark.parametrize('tool', ['check_account_status', 'request_service_qr', 'request_individual_configs'])
@pytest.mark.parametrize('origin', ['bank_reverse', 'custom_origin', 'test_parent'])
@pytest.mark.parametrize('kind', ['composite', 'legacy'])
def test_ai_real_origin_preflight(tmp_path, monkeypatch, _db_templates, tool, origin, kind, caplog):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates)
    calls = []
    try:
        if origin == 'bank_reverse':
            with s.db._get_conn() as conn:
                conn.execute('UPDATE configs SET order_id=NULL,assigned_user_id=? WHERE id=?', (BUYER, s.leg_cid))
            if kind == 'composite':
                _mark_composite(s.db, 'orders', s.leg_oid)
            service_id = f'c{s.leg_cid}'
        elif origin == 'custom_origin':
            oid = s.db.create_order(BUYER, s.comp_auto_pid if kind == 'composite' else s.leg_auto_pid, 9000)
            assert s.db.approve_order_auto(oid)
            with s.db._get_conn() as conn:
                conn.execute('UPDATE custom_configs SET order_id=? WHERE id=?', (oid, s.leg_cc_id))
            service_id = f'x{s.leg_cc_id}'
        else:
            with s.db._get_conn() as conn:
                conn.execute("UPDATE custom_configs SET source='test',product_id=? WHERE id=?",
                             (s.comp_tp_inactive if kind == 'composite' else s.leg_tp_id, s.leg_cc_id))
            service_id = f'x{s.leg_cc_id}'

        async def fetch(link):
            calls.append(('fetch', link))
            return {'ok': False}

        class Provider:
            async def get_user_usage(self, username):
                calls.append(('usage', username))
                return {'status': 'active'}

        def provider(server):
            calls.append(('provider', server['id']))
            return Provider()

        monkeypatch.setattr(ai_support, 'fetch_sub_info', fetch)
        monkeypatch.setattr(ai_support, 'get_provider', provider)
        before = dump(s.db)
        result = asyncio.run(ai_support._run_tool(s.db, BUYER, tool, {'service_id': service_id}))
        if kind == 'composite':
            assert result == {'ok': False, 'reason': 'composite_unsupported'}
            assert calls == []
        elif tool == 'check_account_status':
            assert result['wallet_balance_toman'] == 50000
            assert {r['service_id'] for r in result['active_services']} == {f'c{s.leg_cid}', f'x{s.leg_cc_id}'}
            assert len(calls) == 4
        else:
            assert result == {'ok': True, 'service_id': service_id}
            assert calls == []
        assert dump(s.db) == before
        assert 'fake-password' not in str(result) + caplog.text
        assert 'https://sub.example.invalid' not in str(result) + caplog.text
    finally:
        s.db.close()


def test_catalog_preflights_later_category_before_stock(catalog):
    c = catalog
    second = c.db.add_category('Later category')
    pid = c.db.add_product(second, 'Synthetic composite', 2000)
    c.inject(pid, 'composite', 'sqlite')
    before = dump(c.db)
    result = asyncio.run(ai_support._run_tool(c.db, 5101, 'list_products', {}))
    assert result == {'ok': False, 'reason': 'composite_unsupported'}
    assert c.counts == []
    assert dump(c.db) == before


@pytest.mark.parametrize('tool', ['request_service_qr', 'request_individual_configs'])
def test_composite_empty_link_precedes_link_validation(tmp_path, monkeypatch, _db_templates, tool):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates)
    try:
        _mark_composite(s.db, 'orders', s.leg_oid)
        with s.db._get_conn() as conn:
            conn.execute("UPDATE configs SET link='' WHERE id=?", (s.leg_cid,))
        before = dump(s.db)
        result = asyncio.run(ai_support._run_tool(s.db, BUYER, tool, {'service_id': f'c{s.leg_cid}'}))
        assert result == {'ok': False, 'reason': 'composite_unsupported'}
        assert dump(s.db) == before
    finally:
        s.db.close()
