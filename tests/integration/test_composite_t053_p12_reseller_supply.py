"""Owner tests for the directly callable web self-builder and reseller settlement."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import rweb, mini
from tests.integration.test_composite_legacy_guards import as_row
from tests.integration.test_composite_miniapp_retrieval_guards import dump
from tests.integration.test_composite_miniapp_plisio_reseller import prepare, check_state, check_message


@pytest.mark.parametrize("representation", ["dict", "sqlite"])
@pytest.mark.parametrize("mode", ["row", "main", "legacy", "premigration", "volume"])
def test_direct_web_builder_admission(rweb, monkeypatch, representation, mode, caplog):
    c = rweb
    cat = c.main.add_category("Synthetic supply")
    pid = c.main.add_product(cat, "SECRET-P12-PRODUCT", 50000, is_auto_provision=True, provision_server_id=1, auto_provision_volume_gb=10)
    c.main.grant_reseller_product_credit(5001, pid, 3)
    c.main.adjust_reseller_credit(5001, 50, reason="seed")
    product = dict(c.main.get_product(pid))
    if mode != "premigration":
        with c.main._get_conn() as conn:
            conn.execute("ALTER TABLE products ADD COLUMN service_kind TEXT DEFAULT 'legacy'")
            if mode == "main":
                conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (pid,))
        product["service_kind"] = "composite" if mode == "row" else "legacy"
    events = []
    for name in ("get_custom_config_prefix", "get_panel_server", "get_reseller_panel", "consume_reseller_product_credit", "consume_reseller_credit"):
        original = getattr(c.main, name)
        def observe(*a, _n=name, _o=original, **kw):
            events.append(_n)
            return _o(*a, **kw)
        monkeypatch.setattr(c.main, name, observe)
    before_main, before_local = dump(c.main), dump(c.tenant)
    async def invoke():
        token = c.panel._current_tenant.set(SimpleNamespace(db=c.tenant))
        try:
            return await c.panel._build_reseller_self_config(5001, None if mode == "volume" else as_row(product, representation), 10, 30, None, mode != "volume", 1)
        finally:
            c.panel._current_tenant.reset(token)
    if mode in ("row", "main"):
        for _ in range(2):
            with pytest.raises(HTTPException) as caught:
                asyncio.run(invoke())
            assert (caught.value.status_code, caught.value.detail) == (403, "composite_unsupported")
            assert not events and not c.servers and not c.remote.calls, "self-builder admission precedes prefix, provider, remote account, spend and local write"
            assert dump(c.main) == before_main and dump(c.tenant) == before_local
            assert "SECRET-P12-PRODUCT" not in str(caught.value) + caplog.text
    else:
        result = asyncio.run(invoke())
        assert result == {"username": result["username"], "subscription_url": f'https://sub.example.invalid/{result["username"]}', "volume_gb": 10, "duration_days": 30}
        assert c.remote.calls == [("create_user", result["username"], 10, 30)]
        assert c.main.get_reseller_product_credit(5001, pid) == (3 if mode == "volume" else 2)
        assert c.main.get_reseller_credit(5001) == (40 if mode == "volume" else 50)
        rows = c.tenant.get_custom_configs_for_user(5001)
        assert len(rows) == 1 and rows[0]["source"] == "reseller" and rows[0]["username"] == result["username"]


@pytest.mark.parametrize("representation", ["dict", "sqlite"])
@pytest.mark.parametrize("mode", ["invoice", "secondary", "secondary_legacy", "nonfixed"])
def test_direct_reseller_settlement_admission(mini, monkeypatch, representation, mode, caplog):
    c = mini
    prepare(c, monkeypatch, representation)
    with c.db._get_conn() as conn:
        if mode in ("secondary", "nonfixed"):
            conn.execute("UPDATE products SET service_kind='composite' WHERE id=?", (c.other,))
        text = 'supply [[RESSELLER_SUPPLY_ITEMS:' + json.dumps([{"product_id": c.pid, "quantity": 2}, {"product_id": c.other, "quantity": 1}], separators=(",", ":")) + ']]'
        conn.execute("UPDATE reseller_requests SET request_text=?, supply_model=? WHERE id=?", (text, "volume_credit" if mode == "nonfixed" else "fixed_product", c.rid))
    invoice = dict(c.invoice(c.iid))
    if mode == "invoice":
        invoice["service_kind"] = "composite"
    invoice = as_row(invoice, representation)
    before = dump(c.db)
    async def invoke():
        return await c.server._complete_reseller_gateway_payment(c.db, c.auth[2], invoice)
    if mode in ("invoice", "secondary"):
        for _ in range(2):
            with pytest.raises(ValueError, match="composite_unsupported"):
                asyncio.run(invoke())
            assert c.events == [] and c.messages == [] and dump(c.db) == before, "reseller settlement entry admits before SQL/tier/auth/notice"
            assert "synthetic-reseller-key" not in caplog.text
    else:
        assert asyncio.run(invoke()) is True
        check_state(c, "gold")
        check_message(c, "gold")
        c.events.clear(); c.messages.clear()
        assert asyncio.run(invoke()) is False
        assert c.events == ["complete_reseller_request_gateway_payment"] and not c.messages
