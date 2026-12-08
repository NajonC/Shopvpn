"""P04: typed test origins and reverse bank ownership at signed mutation routes."""
import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _call
from tests.integration.test_composite_miniapp_gets_and_reverse_delete import (
    USER, OTHER_USER, _setup_miniapp, _mark_composite, _seed_null_order_id_bank_row,
)
from tests.integration.test_composite_selected_service_reads import dump, auth_delta

OPS = ("toggle", "rename", "auto-renew", "transfer", "cut-access", "plans", "checkout")


@pytest.mark.parametrize("operation", OPS)
@pytest.mark.parametrize("mode", ["plan", "origin", "legacy_test", "foreign", "invalid_signature"])
def test_typed_test_mutation_admission(tmp_path, tmp_path_factory, monkeypatch, caplog, operation, mode):
    server, db, upserts = _setup_miniapp(tmp_path, tmp_path_factory, monkeypatch,
                                       migrated=True, add_ccp_service_kind=True)
    try:
        sid = db.add_panel_server("Synthetic", "3xui", "https://panel.example.invalid", "fake-user", "fake-password")
        cat = db.add_category("Ordinary")
        pid = db.add_product(cat, "Ordinary origin", 100000)
        cpid = db.create_custom_config_product("Decoy custom", sid, flat_price_per_gb=10000)
        tpid = db.create_test_config_plan("Synthetic test", "tst", sid, 256, 6)
        assert cpid == tpid == pid
        # A legacy test must not inherit the different product namespace's mark.
        _mark_composite(db, "custom_config_products", cpid)
        if mode in {"plan", "foreign", "invalid_signature"}:
            _mark_composite(db, "test_config_plans", tpid)
            db.update_test_config_plan(tpid, is_active=0)
        oid = db.create_order(USER, pid, 100000) if mode == "origin" else None
        if oid:
            _mark_composite(db, "orders", oid)
        cc = db.add_custom_config(USER, sid, "typed_trial", 1, 1,
                                  "https://sub.example.invalid/SECRET-P04-TYPED", source="test",
                                  product_id=tpid, order_id=oid)
        chosen = db.add_product(cat, "Ordinary renewal", 100000, is_auto_provision=True,
                                provision_server_id=sid, auto_provision_volume_gb=20)
        paths = {"plans": "renewal-full-plans", "checkout": "renew-full"}
        url = f"/api/custom-configs/{cc}/{paths.get(operation, operation)}"
        body = {"new_name": "safe_rename"} if operation == "rename" else {"enabled": True} if operation == "auto-renew" else {"target_telegram_id": OTHER_USER} if operation == "transfer" else {"product_id": chosen} if operation == "checkout" else None
        kwargs = {"init_data": "synthetic-invalid-signature"} if mode == "invalid_signature" else {"token": MAIN_TOKEN, "tg_id": OTHER_USER if mode == "foreign" else USER}
        if body is not None:
            kwargs["json"] = body
        db.add_or_update_user(OTHER_USER, f"u{OTHER_USER}", "U")
        upserts.clear()
        before = dump(db)
        for _ in range(2 if mode in {"plan", "origin"} else 1):
            code, result = _call(server, "GET" if operation == "plans" else "POST", url, **kwargs)
            if mode in {"plan", "origin"}:
                assert (code, result) == (403, {"detail": "composite_unsupported"}), "typed composite origin must refuse explicitly before auth"
                assert upserts == [] and dump(db) == before
            elif mode == "invalid_signature":
                assert code == 401 and result == {"detail": "initData نامعتبر است."}
                assert upserts == [] and dump(db) == before
            else:
                assert (code, result) == ((404, {"detail": "کانفیگ یافت نشد یا متعلق به شما نیست."}) if mode == "foreign" else
                                          (403, {"detail": "این قابلیت برای کانفیگ تست در دسترس نیست."}))
                assert len(upserts) == 1 and dump(db) == auth_delta(before), "ordinary test/foreign behavior keeps only legacy auth write"
            assert "SECRET-P04" not in str(result) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize("marker", ["order", "product"])
def test_foreign_reverse_order_does_not_mark_owned_bank(tmp_path, tmp_path_factory, monkeypatch, marker):
    server, db, upserts = _setup_miniapp(tmp_path, tmp_path_factory, monkeypatch, migrated=True)
    try:
        cat = db.add_category("Bank")
        pid = db.add_product(cat, "Ordinary bank", 50000)
        cfg, _ = _seed_null_order_id_bank_row(db, USER, pid, "vless://synthetic@ordinary.invalid")
        other_pid = db.add_product(cat, "Foreign composite", 50000)
        oid = db.create_order(OTHER_USER, other_pid, 50000)
        with db._get_conn() as conn:
            conn.execute("UPDATE orders SET status='approved',config_id=? WHERE id=?", (cfg, oid))
        _mark_composite(db, "orders" if marker == "order" else "products", oid if marker == "order" else other_pid)
        foreign_order = dict(db.get_order(oid))
        upserts.clear()
        code, result = _call(server, "DELETE", f"/api/orders/configs/{cfg}", token=MAIN_TOKEN, tg_id=USER)
        assert (code, result) == (200, {"status": "ok"}), "reverse origin proof requires the same owner"
        assert len(upserts) == 1 and upserts[0][0][0] == USER
        assert db.get_config_by_id(cfg) is None
        assert dict(db.get_order(oid)) == foreign_order, "foreign purchase fields remain unchanged"
    finally:
        db.close()


@pytest.mark.parametrize("mode", ["inactive_offer", "off_panel_offer", "unselected_offer"])
def test_renewal_selection_scope(tmp_path, tmp_path_factory, monkeypatch, mode):
    server, db, upserts = _setup_miniapp(tmp_path, tmp_path_factory, monkeypatch, migrated=True)
    try:
        sid = db.add_panel_server("Synthetic", "3xui", "https://panel.example.invalid", "fake-user", "fake-password")
        other_sid = db.add_panel_server("Other", "3xui", "https://other.example.invalid", "fake-user", "fake-password")
        cat = db.add_category("Renewal")
        cc = db.add_custom_config(USER, sid, "ordinary", 10, 30, "https://sub.example.invalid/ordinary")
        chosen = db.add_product(cat, "Chosen", 100000, is_auto_provision=True, provision_server_id=sid, auto_provision_volume_gb=20)
        other = db.add_product(cat, "Unselected composite", 200000, is_auto_provision=True,
                               provision_server_id=other_sid if mode == "off_panel_offer" else sid)
        _mark_composite(db, "products", other)
        if mode == "inactive_offer":
            with db._get_conn() as conn:
                conn.execute("UPDATE products SET is_active=0 WHERE id=?", (other,))
        db.add_wallet_credit(USER, 30000)
        upserts.clear()
        if mode == "unselected_offer":
            code, result = _call(server, "POST", f"/api/custom-configs/{cc}/renew-full",
                                 token=MAIN_TOKEN, tg_id=USER, json={"product_id": chosen})
            assert code == 200 and result["status"] == "pending_payment" and result["final_price"] == 70000
            assert db.get_wallet_credit(USER) == 0
            order = db.get_order(result["order_id"])
            assert (order["renewal_target_kind"], order["renewal_target_id"], order["wallet_used"], order["status"]) == ("custom", cc, 30000, "pending")
        else:
            before = dump(db)
            code, result = _call(server, "GET", f"/api/custom-configs/{cc}/renewal-full-plans", token=MAIN_TOKEN, tg_id=USER)
            assert code == 200 and result == [{"id": chosen, "name": "Chosen", "price": 100000,
                                               "original_price": None, "discount_percent": None,
                                               "volume_gb": 20, "duration_days": 30}]
            assert dump(db) == auth_delta(before)
        assert len(upserts) == 1 and upserts[0][0][0] == USER
    finally:
        db.close()
