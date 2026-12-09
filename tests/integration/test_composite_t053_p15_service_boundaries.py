"""Owner-written T053-P15 admission ordering and reverse-bank controls."""
import asyncio

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()

import handlers_user
from states import ServiceRenameFlow, ServiceTransferFlow
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_telegram_autorenew_guards import controls
from tests.integration.test_composite_telegram_service_and_ai_parent_guards import (
    BUYER, OTHER_USER, _open_db, _seed_base, _mark_composite,
    _install_fakes, _invoke_cb, _invoke_msg, _flat_callbacks,
)


@pytest.mark.parametrize("action,text,state", [
    ("service_rename_receive", "bad name", ServiceRenameFlow.waiting_suffix),
    ("service_transfer_receive", "not numeric", ServiceTransferFlow.waiting_target_id),
])
def test_composite_submission_precedes_validation(controls, action, text, state, caplog):
    c = controls
    c.inject(c.target, "composite", "sqlite")
    before = dump(c.db)
    sentinel = {"cb_id": f"x{c.target}", "sentinel": "retain"}
    router = handlers_user.create_user_router(c.db)
    events, current, data = _invoke_msg(
        router, action, text, user_id=5101, init_state=state, init_data=sentinel,
    )
    assert len(events) == 1 and events[0].kind == "message_answer"
    assert events[0].text == "composite_unsupported"
    assert current == state.state and data == sentinel
    assert c.calls == [] and dump(c.db) == before
    assert "SECRET-COMPOSITE" not in str(events) + caplog.text


BANK_ACTIONS = [
    ("cb_my_orders_view", "mo_v", False, False),
    ("cb_my_orders_links", "mo_links", False, False),
    ("cb_service_qr", "svc_qr", True, False),
    ("cb_service_renew_start", "svc_renew:time", False, True),
]


@pytest.mark.parametrize("handler,prefix,with_bot,with_state", BANK_ACTIONS)
@pytest.mark.parametrize("origin", ["owned_composite", "foreign_composite", "legacy"])
def test_reverse_bank_service_admission(
    tmp_path, monkeypatch, caplog, handler, prefix, with_bot, with_state, origin,
):
    db = _open_db(tmp_path / "reverse")
    try:
        base = _seed_base(db)
        # Classification must use the originating purchase even with a NULL
        # forward link, and must not borrow a foreign owner's marker.
        with db._get_conn() as conn:
            conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (base.leg_cid,))
            if origin == "foreign_composite":
                conn.execute("UPDATE orders SET user_id=? WHERE id=?", (OTHER_USER, base.leg_bank_oid))
        if origin == "foreign_composite":
            owned = db.create_order(BUYER, base.leg_bank_pid, 10000)
            assert db.approve_order(owned, base.leg_cid)
            with db._get_conn() as conn:
                conn.execute("UPDATE configs SET order_id=NULL WHERE id=?", (base.leg_cid,))
        if origin != "legacy":
            _mark_composite(db, "orders", base.leg_bank_oid)
        fakes = _install_fakes(monkeypatch, db)
        router = handlers_user.create_user_router(db)
        before = dump(db)
        kwargs = dict(with_bot=with_bot, with_state=with_state)
        if with_state:
            kwargs.update(init_state=ServiceRenameFlow.waiting_suffix, init_data={"sentinel": "retain"})
        if origin == "owned_composite":
            with pytest.raises(ValueError, match="^composite_unsupported$"):
                _invoke_cb(router, handler, f"{prefix}:c{base.leg_cid}", **kwargs)
            assert fakes.calls == [] and fakes.effects == []
        else:
            result = _invoke_cb(router, handler, f"{prefix}:c{base.leg_cid}", **kwargs)
            if with_state:
                events, current, data = result
                assert current == handlers_user.RenewalFlow.waiting_amount.state
                assert data["renew_target_id"] == base.leg_cid
                assert data["sentinel"] == "retain"
            else:
                events = result
                assert events
                if handler == "cb_service_qr":
                    assert any(e.kind == "send_photo" and e.chat_id == BUYER for e in events)
                elif handler == "cb_my_orders_links":
                    assert "vless://synthetic-p8@node.invalid" in str(events)
                else:
                    assert f"mo_del:c{base.leg_cid}" in _flat_callbacks(events)
        assert dump(db) == before
        assert "SECRET" not in caplog.text
    finally:
        db.close()
