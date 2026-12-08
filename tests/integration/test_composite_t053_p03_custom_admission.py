"""Signed custom-purchase admission preserves both stores and all funding paths."""
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import use_synthetic_bot_settings
use_synthetic_bot_settings()
import database
from tests.characterization.test_unsupported_surfaces import (
    MAIN_TOKEN, TENANT_TOKEN, _call, _reseller, mini,
)
from tests.integration.test_composite_miniapp_retrieval_guards import dump

USER = 5101
LINK = "https://sub.example.invalid/SECRET-P03-CUSTOM"


@pytest.mark.parametrize("store", ["main", "tenant"])
@pytest.mark.parametrize("funding", ["pending", "wallet", "reseller"])
@pytest.mark.parametrize("marker", ["composite", "legacy", None, "invalid_signature"])
def test_custom_purchase_admission(mini, monkeypatch, caplog, store, funding, marker):
    main = mini.main
    db = main if store == "main" else _reseller(main, mini.rd)
    try:
        if store == "tenant":
            db.set_setting("bot_role", "full_reseller")
        for target in {main, db}:
            target.add_or_update_user(USER, f"u{USER}", "U")
        sid = db.add_panel_server("Synthetic", "3xui", "https://panel.example.invalid", "fake-user", "fake-password")
        db.update_panel_server(sid, used_for_custom_config=1)
        db.set_setting("custom_config_enabled", "1")
        db.add_pricing_tier(1, None, 10000)
        db.add_wallet_credit(USER, 100000 if funding == "wallet" else 30000)
        backend = main
        if funding == "reseller":
            backend.set_reseller_status(USER, True)
            backend.adjust_reseller_credit(USER, 25, reason="synthetic setup")
            backend_sid = sid if db is main else backend.add_panel_server(
                "Synthetic backend", "3xui", "https://backend.example.invalid", "fake-user", "fake-password"
            )
            backend.set_reseller_panel(USER, backend_sid)
        events = []
        real_upsert = database.Database.add_or_update_user

        def upsert(self, *args, **kwargs):
            events.append(("upsert", self.db_path, args[0]))
            return real_upsert(self, *args, **kwargs)

        monkeypatch.setattr(database.Database, "add_or_update_user", upsert)

        async def joined(*args):
            events.append(("join",))

        monkeypatch.setattr(mini.server, "_force_join_check", joined)

        class Provider:
            async def create_user(self, username, volume_gb, days):
                events.append(("create", username, volume_gb, days))
                return SimpleNamespace(username=username, subscription_url=LINK)

            async def delete_user(self, username):
                events.append(("delete", username))

        def provider(server):
            events.append(("factory", server["id"]))
            return Provider()

        monkeypatch.setattr(mini.server, "get_provider", provider)
        before = {target.db_path: dump(target) for target in {main, db}}
        body = {"username": "safe_custom", "volume_gb": 10, "use_credit": funding == "reseller"}
        if marker is not None:
            body["service_kind"] = "composite" if marker == "invalid_signature" else marker
        kwargs = {"token": MAIN_TOKEN if store == "main" else TENANT_TOKEN, "tg_id": USER}
        if marker == "invalid_signature":
            kwargs = {"init_data": "synthetic-invalid-signature"}
        path = "/api/custom-configs" + ("?b=1" if store == "tenant" else "")
        for _ in range(2 if marker == "composite" else 1):
            code, result = _call(mini.server, "POST", path, json=body, **kwargs)
            if marker in {"composite", "invalid_signature"}:
                assert (code, result) == ((403, {"detail": "composite_unsupported"}) if marker == "composite" else
                                          (401, {"detail": "initData نامعتبر است."})), "custom purchase must refuse before admission"
                assert events == [], "no auth upsert, join check or provider effect before refusal"
                assert all(dump(target) == before[target.db_path] for target in {main, db}), "wallet, credit, orders and history must remain byte-for-byte unchanged"
                assert "SECRET-P03" not in str(result) + caplog.text
                continue
            assert code == 200, result
            assert [event[0] for event in events][:2] == ["upsert", "join"]
            assert len([e for e in events if e[0] == "upsert"]) == 1
            with db._get_conn() as conn:
                orders = conn.execute("SELECT user_id,is_custom_config,custom_username,custom_volume_gb,base_price,wallet_used,final_price,status FROM orders").fetchall()
                configs = conn.execute("SELECT user_id,username,volume_gb,duration_days,subscription_url,source,order_id FROM custom_configs").fetchall()
                history = conn.execute("SELECT event_type FROM custom_config_history").fetchall()
            if funding == "reseller":
                assert result == {"status": "approved", "link": LINK, "reseller_credit_left": 15}
                assert backend.get_reseller_credit(USER) == 15 and db.get_wallet_credit(USER) == 30000
                assert orders == [] and [tuple(r) for r in configs] == [(USER, "safe_custom", 10, 30, LINK, "reseller", None)]
            else:
                wallet = 100000 if funding == "wallet" else 30000
                assert db.get_wallet_credit(USER) == 0
                assert [tuple(r) for r in orders] == [(USER, 1, "safe_custom", 10, 100000, wallet, 100000-wallet, "approved" if funding == "wallet" else "pending")]
                if funding == "pending":
                    assert result["status"] == "pending_payment" and result["final_price"] == 70000 and result["order_id"] == 1
                    assert configs == [] and history == [] and [e[0] for e in events] == ["upsert", "join"]
                else:
                    assert result == {"status": "approved", "order_id": 1, "link": LINK}
                    assert [tuple(r) for r in configs] == [(USER, "safe_custom", 10, 30, LINK, "custom_config", 1)]
            if funding != "pending":
                assert [tuple(r) for r in history] == [("purchase",)]
                assert [e for e in events if e[0] == "create"] == [("create", "safe_custom", 10, 30)]
                assert not any(e[0] == "delete" for e in events)
            if db is not main and funding != "reseller":
                assert dump(main) == before[main.db_path], "ordinary tenant purchase must not write the main store"
    finally:
        if db is not main:
            db.close()
