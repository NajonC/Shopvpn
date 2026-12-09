"""Owner-written T053-P16 checks before validation, money and order effects."""
import asyncio

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

import handlers_user
from tests._harness.legacy_bot import (
    FakeCallbackQuery, FakeMessage, FakeUser, TelegramLog, find_handler,
)
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_renewal_checkout import (
    checkout, prepare, BUYER,
)
from tests.integration.test_composite_telegram_service_reads import services
from tests.integration.test_composite_telegram_renewal_parent_guards import (
    _db_templates, _setup_env, _set_wallet, _mark_composite,
    _extract_process_renewal_order, BUYER as MIGRATED_BUYER,
    _create_bank_target,
)


@pytest.mark.parametrize("source", ["selected", "stored"])
def test_amount_composite_precedes_invalid_input(checkout, source):
    c = checkout
    prepare(c, "custom" if source == "selected" else "unrelated", "composite")
    if source == "stored":
        c.stored_kind = "composite"
    data = dict(sentinel="retain", renew_mode="time", renew_cb_id=f"x{c.custom}",
                renew_target_kind="custom", renew_target_id=c.sibling if source == "stored" else c.custom,
                renew_rate=1000)
    asyncio.run(c.state.set_state(handlers_user.RenewalFlow.waiting_amount))
    asyncio.run(c.state.set_data(data))
    before = dump(c.db)
    log = TelegramLog()
    msg = FakeMessage(log, BUYER, from_user=FakeUser(BUYER), text="invalid amount")
    fn = find_handler(c.router, "message", "receive_renewal_amount")
    with pytest.raises(ValueError, match="^composite_unsupported$"):
        asyncio.run(fn(msg, c.state))
    assert log.events == [] and c.effects == [] and c.calls == []
    assert asyncio.run(c.state.get_data()) == data
    assert asyncio.run(c.state.get_state()) == handlers_user.RenewalFlow.waiting_amount.state
    assert dump(c.db) == before


def test_pick_composite_precedes_mode_restriction(checkout):
    c = checkout
    prepare(c, "config", "composite")
    before = dump(c.db)
    log = TelegramLog()
    user = FakeUser(BUYER)
    msg = FakeMessage(log, BUYER, from_user=user)
    call = FakeCallbackQuery(log, user, f"svc_renew_pick:full:c{c.cid}:{c.product}", msg)
    with pytest.raises(ValueError, match="^composite_unsupported$"):
        asyncio.run(find_handler(c.router, "callback_query", "cb_service_renew_pick")(call, c.state))
    assert log.events == [] and c.effects == [] and c.calls == [] and dump(c.db) == before


@pytest.mark.parametrize("source", ["selected", "stored"])
def test_direct_process_checks_both_independent_selections(checkout, source):
    c = checkout
    prepare(c, "custom" if source == "selected" else "unrelated", "composite")
    if source == "stored":
        c.stored_kind = "composite"
    asyncio.run(c.state.set_data({"sentinel": "retain"}))
    before = dump(c.db)
    sent = []

    async def send(text, **kwargs):
        sent.append((text, kwargs))

    proc = _extract_process_renewal_order(c.router)
    with pytest.raises(ValueError, match="^composite_unsupported$"):
        asyncio.run(proc(BUYER, f"x{c.custom}", "time", "custom", c.sibling,
                         0, 3, 3000, "Synthetic", c.state, send, send))
    assert sent == [] and c.effects == [] and c.calls == []
    assert asyncio.run(c.state.get_data()) == {"sentinel": "retain"}
    assert dump(c.db) == before


@pytest.mark.parametrize("marker", ["composite", "legacy"])
def test_direct_reverse_bank_purchase_marker(tmp_path, monkeypatch, _db_templates, marker):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates)
    try:
        from tests._harness.legacy_bot import make_state
        state = make_state(MIGRATED_BUYER)
        _set_wallet(s.db, MIGRATED_BUYER, 1000)
        with s.db._get_conn() as conn:
            conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (s.leg_cid,))
        if marker == "composite":
            _mark_composite(s.db, "orders", s.leg_oid)
        spies.effects.clear()
        before = dump(s.db)
        sent = []

        async def send(text, **kwargs):
            sent.append((text, kwargs))

        proc = _extract_process_renewal_order(router)
        args = (MIGRATED_BUYER, f"c{s.leg_cid}", "time", "config", s.leg_cid,
                0, 3, 3000, "Synthetic", state, send, send)
        if marker == "composite":
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                asyncio.run(proc(*args))
            assert sent == [] and spies.effects == [] and dump(s.db) == before
        else:
            asyncio.run(proc(*args))
            rows = [o for o in s.db.get_user_orders(MIGRATED_BUYER) if o["is_renewal"]]
            assert len(rows) == 1
            assert (rows[0]["wallet_used"], rows[0]["final_price"], rows[0]["renewal_target_id"]) == (1000, 2000, s.leg_cid)
            assert s.db.get_wallet_credit(MIGRATED_BUYER) == 0 and sent
            assert [e[0] for e in spies.effects] == ["add_wallet_credit", "create_renewal_order"]
    finally:
        s.db.close()


def test_direct_hidden_callback_independent_of_legacy_target(tmp_path, monkeypatch, _db_templates):
    s, spies, router = _setup_env(tmp_path, monkeypatch, _db_templates)
    try:
        from tests._harness.legacy_bot import make_state
        state = make_state(MIGRATED_BUYER)
        cb_id, _ = _create_bank_target(s, "bank_disabled_cfg_product")
        _set_wallet(s.db, MIGRATED_BUYER, 1000)
        spies.effects.clear()
        before = dump(s.db)
        sent = []

        async def send(text, **kwargs):
            sent.append((text, kwargs))

        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(_extract_process_renewal_order(router)(
                MIGRATED_BUYER, cb_id, "time", "custom", s.leg_cc_id,
                0, 3, 3000, "Synthetic", state, send, send,
            ))
        assert sent == [] and spies.effects == [] and dump(s.db) == before
        assert asyncio.run(state.get_state()) is None and asyncio.run(state.get_data()) == {}
    finally:
        s.db.close()
