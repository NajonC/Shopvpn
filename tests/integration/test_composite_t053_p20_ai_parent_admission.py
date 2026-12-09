"""Owner checks for parent-only AI refusal before history, wallet and secret reads."""
import asyncio

import pytest
from tests._harness.legacy_bot import use_synthetic_bot_settings

use_synthetic_bot_settings()
import ai_support

from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_ai_parent_resolution_guards import (
    BUYER, _open_db, _seed_base, _mark_composite, _tool_args, _expected_custom_ok,
)
from tests.integration.test_composite_telegram_renewal_checkout import checkout, prepare
from tests.integration.test_composite_ai_purchase_dispatch import dispatch
from tests.integration.test_composite_telegram_service_reads import services, BUYER as TELEGRAM_BUYER

CUSTOM_TOOLS = [
    "set_service_auto_renew", "get_service_history", "request_toggle_service_enabled",
    "request_rename_service", "request_regenerate_service_access",
    "request_transfer_service", "request_delete_service",
]


@pytest.mark.parametrize("tool", CUSTOM_TOOLS)
@pytest.mark.parametrize("composite", [False, True])
def test_custom_origin_preflight_before_sensitive_reads(tmp_path, monkeypatch, caplog, tool, composite):
    db = _open_db(tmp_path / "custom")
    try:
        base = _seed_base(db)
        if composite:
            _mark_composite(db, "orders", base.leg_custom_oid)
        expected = _expected_custom_ok(db, tool, base.leg_cc_id, base.leg_auto_pid)
        reads = []
        for name in ["get_panel_server", "get_user", "get_custom_config_history",
                     "get_custom_config_prefix", "is_custom_username_taken", "get_wallet_credit"]:
            original = getattr(db, name)
            def observed(*a, _name=name, _original=original, **kw):
                reads.append(_name)
                return _original(*a, **kw)
            monkeypatch.setattr(db, name, observed)
        before = dump(db)
        args = _tool_args(tool, f"x{base.leg_cc_id}", renewal_pid=base.leg_auto_pid)
        result = asyncio.run(ai_support._run_tool(db, BUYER, tool, args))
        if composite:
            assert result == {"ok": False, "reason": "composite_unsupported"}
            assert reads == []
        else:
            assert result == expected
        assert dump(db) == before
        assert "SECRET-" not in str(result) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize("tool", ["calculate_renewal_cost", "renew_service_with_wallet"])
@pytest.mark.parametrize("state", ["active_auto", "inactive", "nonauto"])
@pytest.mark.parametrize("composite", [False, True])
def test_full_sku_preflight_before_wallet_read(tmp_path, monkeypatch, tool, state, composite):
    db = _open_db(tmp_path / "sku")
    try:
        base = _seed_base(db)
        with db._get_conn() as conn:
            conn.execute("UPDATE products SET is_active=?,is_auto_provision=? WHERE id=?",
                         (int(state != "inactive"), int(state != "nonauto"), base.leg_auto_pid))
        if composite:
            _mark_composite(db, "products", base.leg_auto_pid)
        reads = []
        original = db.get_wallet_credit
        def balance(*a):
            reads.append(a)
            return original(*a)
        monkeypatch.setattr(db, "get_wallet_credit", balance)
        before = dump(db)
        result = asyncio.run(ai_support._run_tool(db, BUYER, tool, _tool_args(tool, f"x{base.leg_cc_id}", renewal_pid=base.leg_auto_pid)))
        if composite:
            assert result == {"ok": False, "reason": "composite_unsupported"}
            assert reads == []
        elif state != "active_auto":
            assert result == {"ok": False, "reason": "product_not_found"}
            assert reads == []
        else:
            assert result == _expected_custom_ok(db, tool, base.leg_cc_id, base.leg_auto_pid)
            assert reads == [(BUYER,)]
        assert dump(db) == before
    finally:
        db.close()


@pytest.mark.parametrize("source,mode", [("custom", "full"), ("custom", "time"), ("custom", "volume"), ("product", "full")])
@pytest.mark.parametrize("composite", [False, True])
def test_telegram_renewal_preflight_before_rate_and_wallet_reads(checkout, monkeypatch, source, mode, composite):
    c = checkout
    kind = "composite" if composite else "legacy"
    prepare(c, source if source == "custom" else "unrelated", kind, "sqlite", 5000)
    c.product_kind = kind if source == "product" else None
    c.db.set_setting("renewal_price_per_gb", "1000")
    c.db.set_setting("renewal_price_per_day", "1000")
    reads = []
    setting, balance = c.db.get_setting, c.db.get_wallet_credit
    def observed_setting(key, *a):
        if key in ("renewal_price_per_gb", "renewal_price_per_day"):
            reads.append(key)
        return setting(key, *a)
    def observed_balance(*a):
        reads.append("wallet")
        return balance(*a)
    monkeypatch.setattr(c.db, "get_setting", observed_setting)
    monkeypatch.setattr(c.db, "get_wallet_credit", observed_balance)
    before = dump(c.db)
    action = dict(type="finalize_wallet_renewal", service_id=f"x{c.custom}", mode=mode,
                  product_id=c.product, amount=3)
    if composite:
        with pytest.raises(ValueError, match="^composite_unsupported$"):
            asyncio.run(dispatch(c, monkeypatch, action, user=TELEGRAM_BUYER))
        assert reads == [] and c.effects == [] and c.calls == []
        assert [v for v in dump(c.db) if "ai_" not in v] == [v for v in before if "ai_" not in v]
    else:
        asyncio.run(dispatch(c, monkeypatch, action, user=TELEGRAM_BUYER))
        assert balance(TELEGRAM_BUYER) == 2000
        assert [e[0] for e in c.effects] == ["add_wallet_credit", "create_renewal_order", "engine", "approve_renewal_order"]


@pytest.mark.parametrize("tool", ["calculate_renewal_cost", "renew_service_with_wallet", "request_delete_service"])
@pytest.mark.parametrize("composite", [False, True])
def test_null_forward_bank_origin_preflight(tmp_path, monkeypatch, tool, composite):
    db = _open_db(tmp_path / "bank")
    try:
        base = _seed_base(db)
        with db._get_conn() as conn:
            conn.execute("UPDATE configs SET order_id=NULL,assigned_user_id=? WHERE id=?", (BUYER, base.leg_cid))
        if composite:
            _mark_composite(db, "orders", base.leg_bank_oid)
        reads = []
        original = db.get_wallet_credit
        def balance(*a):
            reads.append(a)
            return original(*a)
        monkeypatch.setattr(db, "get_wallet_credit", balance)
        before = dump(db)
        sid = f"c{base.leg_cid}"
        result = asyncio.run(ai_support._run_tool(db, BUYER, tool, _tool_args(tool, sid, renewal_pid=base.leg_auto_pid)))
        if composite:
            assert result == {"ok": False, "reason": "composite_unsupported"}
            assert reads == []
        elif tool == "request_delete_service":
            assert result == {"ok": True, "service_id": sid}
        else:
            assert result == {"ok": True, "service_id": sid, "mode": "time", "amount": 10,
                              "product_id": None, "price_toman": 3000, "summary": "10 روز",
                              "wallet_balance_toman": 50000, "wallet_covers_full_amount": True}
            assert reads == [(BUYER,)]
        assert dump(db) == before
    finally:
        db.close()
