"""T052-P12: real SQL reverse origins, hidden rows, transferred ownership and repeats."""
import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import handlers_user
from tests.integration import test_composite_telegram_service_and_ai_parent_guards as p
from tests.integration.test_composite_ai_catalog_legacy import dump


@pytest.mark.parametrize('action', ['delete_ask', 'delete_confirm'])
@pytest.mark.parametrize('hidden', [False, True])
@pytest.mark.parametrize('marker', ['order', 'product'])
@pytest.mark.parametrize('owned_origin', [True, False])
def test_bank_reverse_purchase_admission(tmp_path, monkeypatch, caplog, action, hidden, marker, owned_origin):
    db = p._open_db(tmp_path / 'reverse')
    try:
        b = p._seed_base(db)
        pid = db.add_product(b.cat, p.CANARY + '-origin', 10000)
        oid = db.create_order(p.BUYER if owned_origin else p.OTHER_USER, pid, 10000)
        p._mark_composite(db, 'orders' if marker == 'order' else 'products', oid if marker == 'order' else pid)
        with db._get_conn() as conn:
            conn.execute('UPDATE configs SET order_id=NULL,is_disabled=? WHERE id=?', (int(hidden), b.leg_cid))
            conn.execute("UPDATE orders SET config_id=?,status='rejected' WHERE id=?", (b.leg_cid, oid))
            if hidden:
                conn.execute('UPDATE orders SET user_deleted=1 WHERE id=?', (b.leg_bank_oid,))
        f = p._install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        name, prefix = p.DESTRUCT_HANDLERS[action]
        before = dump(db)
        if owned_origin:
            with pytest.raises(ValueError, match='^composite_unsupported$'):
                p._invoke_cb(router, name, f'{prefix}:c{b.leg_cid}')
            assert dump(db) == before and f.effects == [] and f.calls == []
        else:
            events = p._invoke_cb(router, name, f'{prefix}:c{b.leg_cid}')
            assert 'composite' not in str(events).lower()
            if action == 'delete_confirm':
                assert db.get_config_by_id(b.leg_cid) is None
                assert f.effects == [('delete_owned_config', b.leg_cid, p.BUYER)]
                retained = db.get_order(oid)
                assert retained['user_id'] == p.OTHER_USER and retained['status'] == 'rejected'
            else:
                assert dump(db) == before and f.effects == []
                expected = f'mo_delok:c{b.leg_cid}'
                assert (expected in p._flat_callbacks(events)) is (not hidden)
        assert p.CANARY not in caplog.text
    finally:
        db.close()


@pytest.mark.parametrize('action', ['delete_ask', 'delete_confirm'])
@pytest.mark.parametrize('transferred', [False, True])
def test_custom_origin_follows_current_owner(tmp_path, monkeypatch, action, transferred):
    db = p._open_db(tmp_path / 'custom')
    try:
        b = p._seed_base(db)
        if transferred:
            assert db.transfer_custom_config(b.leg_cc_id, p.BUYER, p.OTHER_USER)
        p._mark_composite(db, 'orders', b.leg_custom_oid)
        f = p._install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        name, prefix = p.DESTRUCT_HANDLERS[action]
        before = dump(db)
        if not transferred:
            with pytest.raises(ValueError, match='^composite_unsupported$'):
                p._invoke_cb(router, name, f'{prefix}:x{b.leg_cc_id}')
            assert dump(db) == before and f.effects == [] and f.calls == []
        else:
            events = p._invoke_cb(router, name, f'{prefix}:x{b.leg_cc_id}', user_id=p.OTHER_USER)
            assert 'composite' not in str(events).lower()
            if action == 'delete_confirm':
                assert db.get_custom_config_owned(b.leg_cc_id, p.OTHER_USER) is None
                assert f.effects == [('delete_remote', 'leg_custom_1'), ('delete_owned_custom_config', b.leg_cc_id, p.OTHER_USER)]
            else:
                assert dump(db) == before and f.effects == []
                assert f'mo_delok:x{b.leg_cc_id}' in p._flat_callbacks(events)
    finally:
        db.close()


@pytest.mark.parametrize('kind', ['config', 'custom'])
def test_deletion_repeat_preserves_remaining_history(tmp_path, monkeypatch, kind):
    db = p._open_db(tmp_path / 'repeat', migrated=False)
    try:
        b = p._seed_base(db)
        f = p._install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        cb = f'c{b.leg_cid}' if kind == 'config' else f'x{b.leg_cc_id}'
        p._invoke_cb(router, 'cb_my_orders_delete_confirm', f'mo_delok:{cb}')
        before = dump(db)
        effects = list(f.effects)
        events = p._invoke_cb(router, 'cb_my_orders_delete_confirm', f'mo_delok:{cb}')
        assert dump(db) == before
        # Legacy bank repeats still call the owned-row deletion method; custom repeats do not contact the provider.
        assert f.effects == (effects + [('delete_owned_config', b.leg_cid, p.BUYER)] if kind == 'config' else effects)
        assert 'شاید قبلاً حذف شده' in events[0].text
    finally:
        db.close()
