"""T050kt/GAP-01: authenticated fixed-product supply grant before local effects.

Only the selected-row discriminator is projected. Routing, authentication,
permission checks, inventory, credit logs and admin audits use the real app/SQL.
"""
import asyncio
from types import SimpleNamespace

import httpx
import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
from tests._harness.legacy_web import load_admin_panel, session_cookie
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_ai_catalog_legacy import dump

RESELLER = 6101
OTHER_RESELLER = 6102
DELTA = 4
REASON = "synthetic selected supply"


@pytest.fixture
def inventory(tmp_path, monkeypatch):
    db = database.Database(str(tmp_path / "inventory.db"))
    db.init_db(9001)
    for user in (RESELLER, OTHER_RESELLER):
        db.add_or_update_user(user, "synthetic", "Synthetic")
    with db._get_conn() as conn:
        conn.execute("UPDATE users SET is_reseller=1 WHERE telegram_id IN (?,?)", (RESELLER, OTHER_RESELLER))
    category = db.add_category("Synthetic supply")
    product = db.add_product(category, "Selected supply", 1000, is_auto_provision=True)
    sibling = db.add_product(category, "Unrelated supply", 2000, is_auto_provision=True)
    db.grant_reseller_product_credit(RESELLER, sibling, 7)
    db.grant_reseller_product_credit(OTHER_RESELLER, product, 11)
    assert db.create_web_admin("decoy", "synthetic-hash", role="owner") == 1
    admin = db.create_web_admin("owner", "synthetic-hash", role="owner")
    assert admin == 2
    web = load_admin_panel(tmp_path)
    monkeypatch.setattr(web.MAIN_TENANT, "db", db)
    c = SimpleNamespace(db=db, web=web, product=product, sibling=sibling, admin=admin, effects=[])
    adjust = db.adjust_reseller_product_credit
    audit = db.log_admin_action

    def observe_adjust(reseller, selected, delta, admin_id=None, reason=None):
        c.effects.append(("adjust", reseller, selected, delta, admin_id, reason))
        return adjust(reseller, selected, delta, admin_id=admin_id, reason=reason)

    def observe_audit(*args):
        # Observe persisted credit/log at audit time; no assertions inside HTTP.
        with db._get_conn() as conn:
            rows = [tuple(r) for r in conn.execute(
                "SELECT user_id,delta_gb,reason,admin_id FROM reseller_credit_log ORDER BY id"
            )]
        c.effects.append(("audit", args, db.get_reseller_product_credit(RESELLER, product), rows))
        return audit(*args)

    monkeypatch.setattr(db, "adjust_reseller_product_credit", observe_adjust)
    monkeypatch.setattr(db, "log_admin_action", observe_audit)
    try:
        yield c
    finally:
        db.close()


def supply(c):
    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=c.web.app, raise_app_exceptions=False),
            base_url="http://panel.test",
        ) as client:
            return await client.post(
                f"/api/resellers/{RESELLER}/products/{c.product}/inventory",
                headers={"Cookie": "panel_session=" + session_cookie(c.web.ADMIN_PANEL_SECRET, c.admin, "owner", "owner")},
                json={"delta": DELTA, "reason": REASON},
            )
    return asyncio.run(request())


@pytest.mark.parametrize("initial", [None, 3], ids=["insert", "update"])
@pytest.mark.parametrize("representation", ["dict", "sqlite"])
@pytest.mark.parametrize("marker", [None, "legacy", "composite", "unrelated"])
def test_inventory_supply_before_credit_log_audit(inventory, monkeypatch, initial, representation, marker):
    c = inventory
    if initial is not None:
        c.db.grant_reseller_product_credit(RESELLER, c.product, initial)
    # Seed valid alternate targets/owners above, then isolate this request's log.
    with c.db._get_conn() as conn:
        conn.execute("DELETE FROM reseller_credit_log")
    original = c.db.get_product

    def project(key):
        row = original(key)
        if row is None:
            return None
        data = dict(row)
        data.pop("service_kind", None)
        if key == c.product and marker in ("legacy", "composite"):
            data["service_kind"] = marker
        if key == c.sibling and marker == "unrelated":
            data["service_kind"] = "composite"
        return as_row(data, representation)

    monkeypatch.setattr(c.db, "get_product", project)
    assert c.db.is_reseller(RESELLER)
    assert original(c.product)["is_active"] and original(c.product)["is_auto_provision"]
    before = dump(c.db)
    response = supply(c)
    if marker == "composite":
        assert c.effects == [], "composite supply reached credit adjustment or admin audit"
        assert dump(c.db) == before, "composite supply changed inventory, credit log or audit"
        assert response.status_code == 403 and "composite" in response.json()["detail"].lower()
        return

    quantity = (initial or 0) + DELTA
    assert response.status_code == 200 and response.json() == {"ok": True, "qty_remaining": quantity}
    detail = f"نماینده {RESELLER} | محصول {c.product} | {DELTA:+d}"
    credit_row = (RESELLER, 0, REASON, c.admin)
    audit_args = (c.admin, "reseller_product_inventory", detail, "reseller", RESELLER)
    assert c.effects == [
        ("adjust", RESELLER, c.product, DELTA, c.admin, REASON),
        ("audit", audit_args, quantity, [credit_row]),
    ], "selected grant/log must precede the exact attributed audit"
    with c.db._get_conn() as conn:
        credit = [tuple(r) for r in conn.execute(
            "SELECT reseller_id,product_id,qty_remaining FROM reseller_product_credit ORDER BY reseller_id,product_id"
        )]
        assert credit == sorted([
            (RESELLER, c.product, quantity), (RESELLER, c.sibling, 7), (OTHER_RESELLER, c.product, 11),
        ])
        assert [tuple(r) for r in conn.execute(
            "SELECT user_id,delta_gb,reason,admin_id FROM reseller_credit_log ORDER BY id"
        )] == [credit_row]
        assert [tuple(r) for r in conn.execute(
            "SELECT admin_id,action,details,record_type,record_id FROM admin_logs ORDER BY id"
        )] == [(c.admin, "reseller_product_inventory", detail, "reseller", str(RESELLER))]
