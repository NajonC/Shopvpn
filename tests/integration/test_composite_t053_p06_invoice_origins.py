"""Every signed invoice binding rejects origin-only composites before auth/payment."""
import re

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
import extra_gateway_payment
import extra_gateway_registry
from tests.characterization.test_unsupported_surfaces import MAIN_TOKEN, _call, _load_miniapp
from tests.integration.test_composite_t053_p05_receipt_origins import TARGETS, MODES, CANARY, USER, OTHER_USER, seed_origin
from tests.integration.test_composite_miniapp_retrieval_guards import dump

BINDINGS = ["crypto", "abangateway", "blupal", "noapay", "extra", "custom", "card_auto"]
CASES = [(binding, target, mode) for binding in BINDINGS for target in TARGETS for mode in MODES]
CASES += [(binding, "bank_reverse", "origin_during_membership") for binding in BINDINGS]


@pytest.mark.parametrize("binding,target,mode", CASES, ids=[f"{a}-{b}-{c}" for a, b, c in CASES])
def test_signed_invoice_origin_admission(tmp_path, tmp_path_factory, monkeypatch, caplog, binding, target, mode):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid = seed_origin(tmp_path, target, mode)
    try:
        monkeypatch.setattr(server, "main_db", db)
        db.set_setting("force_join_enabled", "1")
        db.set_setting("force_join_channel", "@synthetic_channel")
        gateway = "zarinpal"
        monkeypatch.setattr(extra_gateway_payment, "API_BASE_URL", "https://mini.example.invalid")
        db.set_setting(extra_gateway_registry.enable_setting(gateway), "1")
        for field in extra_gateway_registry.GATEWAYS[gateway]["fields"]:
            if field["required"]:
                db.set_setting(field["setting"], "1" if field["numeric"] else "synthetic-key")
        events = []
        real_auth = database.Database.add_or_update_user
        def authenticate(self, *a, **kw):
            events.append(("auth", a, kw))
            return real_auth(self, *a, **kw)
        monkeypatch.setattr(database.Database, "add_or_update_user", authenticate)
        actor = OTHER_USER if mode == "foreign_request" else USER
        async def member(token, channel, uid):
            assert (token, channel, uid) == (MAIN_TOKEN, "@synthetic_channel", actor)
            events.append(("member",))
            if mode == "origin_during_membership":
                with db._get_conn() as conn:
                    conn.execute("UPDATE orders SET service_kind='composite' WHERE config_id IS NOT NULL")
            return True
        monkeypatch.setattr(server, "_is_channel_member_http", member)
        def effect(*a, **kw):
            events.append(("invoice", a, kw, dump(db)))
            return {"synthetic_invoice": binding}
        async def async_effect(*a, **kw):
            return effect(*a, **kw)
        wrapper = "_create_card_to_card_invoice_for" if binding == "card_auto" else "_create_custom_gateway_invoice_for" if binding == "custom" else "_create_extra_gateway_invoice" if binding == "extra" else f"_create_{binding}_invoice_for"
        monkeypatch.setattr(server, wrapper, effect if binding == "card_auto" else async_effect)
        suffix = f"extra-invoice/{gateway}" if binding == "extra" else "custom-invoice/synthetic" if binding == "custom" else "card-auto-invoice" if binding == "card_auto" else f"{binding}-invoice"
        before = dump(db)
        for _ in range(2 if mode in ("origin_order", "origin_product") else 1):
            code, result = _call(server, "POST", f"/api/orders/{oid}/{suffix}", token=MAIN_TOKEN, tg_id=actor,
                **({"init_data": "user=%7B%22id%22%3A5101%7D&hash=deadbeef"} if mode == "bad_signature" else {}))
            if mode in ("origin_order", "origin_product", "bad_signature"):
                assert events == [], "invoice admission precedes first auth upsert, membership call and payment effect"
                assert dump(db) == before, "invoice refusal preserves all SQL including sqlite_sequence"
                assert (code, result) == ((401, {"detail": "initData نامعتبر است."}) if mode == "bad_signature" else (403, {"detail": "composite_unsupported"}))
                assert CANARY not in str(result) + caplog.text
            elif mode == "foreign_request":
                assert code == 404 and "composite" not in str(result).lower()
                assert events == [("auth", (actor, f"u{actor}", "U"), {}), ("member",)]
            elif mode == "origin_during_membership":
                assert [e[0] for e in events] == ["auth", "member"], "recheck selected origin after controlled membership interleaving and before invoice effect"
                assert (code, result) == (403, {"detail": "composite_unsupported"})
                assert db.get_order(oid)["status"] == "pending"
            else:
                assert (code, result) == (200, {"synthetic_invoice": binding})
                assert [e[0] for e in events] == ["auth", "member", "invoice"]
                expected = [re.sub(r"(INSERT INTO \"sqlite_sequence\" VALUES\('users',)([0-9]+)(\);)",
                    lambda m: m[1] + str(int(m[2]) + 1) + m[3], line) for line in before]
                assert events[-1][-1] == dump(db) == expected
                args = events[-1][1]
                assert args[0] is db
                assert (args[1:5] if binding == "card_auto" else args[4:7] if binding in ("extra", "custom") else args[3:6]) == (("order", oid, actor, 50000) if binding == "card_auto" else ("order", oid, 50000))
    finally:
        db.close()
