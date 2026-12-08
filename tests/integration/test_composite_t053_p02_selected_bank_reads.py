"""T053 Finding 4: real signed reads bind the selected bank's own product."""
import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _call
from tests.integration.test_composite_miniapp_gets_and_reverse_delete import (
    USER, OTHER_USER, _setup_miniapp, _mark_composite, _seed_approved_bank_order,
)
from tests.integration.test_composite_selected_service_reads import auth_delta, dump

LINK = 'https://sub.example.invalid/SECRET-T053-BANK'
CASES = [(entry, mode) for entry in ('orders', 'sub') for mode in (
    'own_product', 'legacy', 'premigration', 'foreign_product', 'invalid_signature', 'foreign_owner'
)] + [('orders', 'omitted_direct_order')]


@pytest.mark.parametrize('entry,mode', CASES, ids=[f'{e}-{m}' for e,m in CASES])
def test_selected_bank_product_admission(tmp_path, tmp_path_factory, monkeypatch, caplog, entry, mode):
    server, db, upserts = _setup_miniapp(tmp_path, tmp_path_factory, monkeypatch,
                                       migrated=mode != 'premigration')
    db.add_or_update_user(OTHER_USER, f'u{OTHER_USER}', 'U')
    fetched = []
    async def fetch(link):
        fetched.append(link)
        return {'ok': False, 'selected': link}
    monkeypatch.setattr(server, 'fetch_sub_info', fetch)
    try:
        cat = db.add_category('Bank products')
        ordinary = db.add_product(cat, 'Ordinary order product', 50000)
        bank_product = db.add_product(cat, 'Selected bank product', 50000)
        oid, cfg = _seed_approved_bank_order(db, USER, bank_product, LINK)
        # The order is deliberately ordinary. Its selected config retains its
        # different own product; an order-only guard cannot detect this case.
        with db._get_conn() as conn:
            conn.execute('UPDATE orders SET product_id=? WHERE id=?', (ordinary, oid))
        assert db.get_order(oid)['product_id'] == ordinary
        assert db.get_config_by_id(cfg)['product_id'] == bank_product
        if mode in ('own_product', 'invalid_signature', 'foreign_owner'):
            _mark_composite(db, 'products', bank_product)
        if mode == 'foreign_product':
            foreign = db.add_product(cat, 'Foreign composite', 90000)
            _seed_approved_bank_order(db, OTHER_USER, foreign, 'https://sub.example.invalid/foreign')
            _mark_composite(db, 'products', foreign)
        if mode == 'omitted_direct_order':
            direct = db.add_product(cat, 'Direct', 70000, is_auto_provision=True)
            hidden = db.create_order(USER, direct, 70000)
            sid = db.add_panel_server('Synthetic', '3xui', 'https://panel.example.invalid', 'synthetic-user', 'synthetic-pass')
            db.add_custom_config(USER, sid, 'hidden_direct', 10, 30,
                                 'https://sub.example.invalid/hidden', order_id=hidden)
            with db._get_conn() as conn:
                conn.execute("UPDATE orders SET status='approved' WHERE id=?", (hidden,))
            _mark_composite(db, 'orders', hidden)
            assert hidden in {c['order_id'] for c in db.get_custom_configs_for_user(USER)}
        upserts.clear()
        before = dump(db)
        kwargs = {'token': MAIN_TOKEN, 'tg_id': OTHER_USER if mode == 'foreign_owner' else USER}
        if mode == 'invalid_signature':
            kwargs = {'init_data': 'synthetic-invalid-signature'}
        code, result = _call(server, 'GET', '/api/orders' if entry == 'orders' else '/api/sub-info',
                             params={} if entry == 'orders' else {'link': LINK}, **kwargs)
        assert code != 500, result
        if mode == 'invalid_signature':
            assert code == 401 and result == {'detail': 'initData نامعتبر است.'}
            assert upserts == [] and fetched == [] and dump(db) == before
        elif mode == 'own_product':
            assert code == 403 and result == {'detail': 'composite_unsupported'}, 'selected bank own product must refuse explicitly'
            assert upserts == [] and fetched == [] and dump(db) == before, 'refuse before first auth write/export/fetch'
        else:
            actor = OTHER_USER if mode == 'foreign_owner' else USER
            assert len(upserts) == 1 and upserts[0][0] == (actor, f'u{actor}', 'U')
            assert dump(db) == auth_delta(before), 'legacy path preserves all SQL except one auth sequence increment'
            if mode == 'foreign_owner':
                assert fetched == []
                assert (code, result) == ((200, []) if entry == 'orders' else (403, {'detail': 'forbidden'}))
            elif entry == 'orders':
                assert code == 200 and len(result) == 1 and result[0]['id'] == oid
                assert result[0]['product_name'] == 'Ordinary order product'
                assert result[0]['link'] == LINK and result[0]['links'] == [LINK] and result[0]['config_ids'] == [cfg]
                assert fetched == []
            else:
                assert code == 200 and result == {'ok': False, 'selected': LINK} and fetched == [LINK]
        if mode in ('own_product', 'invalid_signature', 'foreign_owner'):
            assert 'SECRET-T053-BANK' not in str(result) + caplog.text
    finally:
        db.close()
