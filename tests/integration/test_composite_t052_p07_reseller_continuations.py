"""Independent resumed percent and payment-method helper admission."""
import asyncio
import inspect

import pytest

from tests.integration.test_composite_telegram_review_quote import review
from tests.integration.test_composite_admin_initial_supply import initial_supply
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, project, stored
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row
from tests._harness.legacy_bot import FakeCallbackQuery, FakeMessage, FakeUser, find_handler


@pytest.mark.parametrize("entry", ["apply-percent", "accept-percent", "payment-helper"])
@pytest.mark.parametrize("marker", ["composite", "legacy", None])
@pytest.mark.parametrize("representation", ["dict", "sqlite"])
def test_resumed_admin_helpers(review, monkeypatch, entry, marker, representation):
    c = review
    c.db.set_setting("card_to_card_enabled", "1")
    req = stored(c, "single")
    with c.db._get_conn() as conn:
        conn.execute("UPDATE reseller_requests SET status='pending_review',claimed_by=9001,proposed_percent=12 WHERE id=?", (req["id"],))
    project(c, monkeypatch, marker)
    original = c.db.get_reseller_request
    monkeypatch.setattr(c.db, "get_reseller_request", lambda ident: (
        as_row(dict(row), representation) if (row := original(ident)) is not None else None
    ))
    data = {"keep": 7, "resreq_request_id": req["id"], "resreq_price": 12000,
            "resreq_percent_kind": "discount", "resreq_percent_low": 1,
            "resreq_percent_high": 100, "resreq_discount_percent": 11}
    async def seed():
        await c.context.set_state("AdminResellerRequestFlow:waiting_percent")
        await c.context.set_data(data)
    asyncio.run(seed())
    before, fsm = dump(c.db), c.reviewstate()
    c.log.events.clear()
    c.events.clear()
    c.effects.clear()
    process = find_handler(c.router, "message", "process_resreq_percent")
    apply = inspect.getclosurevars(process).nonlocals["_resreq_apply_percent"]
    payment = inspect.getclosurevars(apply).nonlocals["_resreq_show_payment_methods"]
    accept = find_handler(c.router, "callback_query", "cb_resreq_accept_percent")
    async def invoke():
        message = FakeMessage(c.log, 9001, from_user=FakeUser(9001), text="12")
        if entry == "apply-percent":
            await apply(message, c.context, 9001, 12)
        elif entry == "payment-helper":
            await payment(message, c.context, c.db.get_reseller_request(req["id"]), 12000)
        else:
            await accept(FakeCallbackQuery(c.log, FakeUser(9001), "rrpct:accept", message), c.context)
    asyncio.run(invoke())
    assert dump(c.db) == before and not c.events and not c.effects
    if marker == "composite":
        assert c.reviewstate() == fsm, "composite resumed helper changed FSM before admission"
        assert len(c.log.events) == 1 and "composite" in (c.log.events[0].text or "").lower()
        if entry == "accept-percent":
            assert c.log.events[0].kind == "callback_answer" and c.log.events[0].show_alert
    else:
        state, current = c.reviewstate()
        assert state == "AdminResellerRequestFlow:waiting_payment_methods"
        assert current["keep"] == 7 and current["resreq_request_id"] == req["id"]
        assert current["resreq_discount_percent"] == (11 if entry == "payment-helper" else 12)
        assert current["resreq_pm_items"] and current["resreq_pm_selected"]
        assert any(e.kind == "message_answer" and "12,000" in (e.text or "") for e in c.log.events)
