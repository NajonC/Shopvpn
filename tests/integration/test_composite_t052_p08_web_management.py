"""Reviewer-added caller coverage for each management dispatch and pre-wipe supply."""
import asyncio
from types import SimpleNamespace

import httpx
import pytest

from tests.integration.test_composite_telegram_service_reads import services
from tests.integration.test_composite_admin_custom_mutations import webcustom
from tests.integration.test_composite_admin_initial_supply import initial_supply, http
from tests.integration.test_composite_no_bot_fulfillment import fulfillment, project, OWNER
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row
from tests._harness.legacy_web import session_cookie


@pytest.mark.parametrize("action", ["toggle", "rename", "auto-renew", "cut-access", "bank-disable"])
@pytest.mark.parametrize("marker", ["composite", "legacy", None])
@pytest.mark.parametrize("representation", ["dict", "sqlite"])
def test_each_web_management_dispatch(webcustom, monkeypatch, caplog, action, marker, representation):
    c = webcustom
    c.mark("custom", marker, representation)
    original_bank = c.db.get_config_by_id
    def bank(ident):
        row = original_bank(ident)
        if row is None:
            return None
        data = dict(row)
        if marker is not None and ident == c.cid:
            data["service_kind"] = marker
        return as_row(data, representation)
    monkeypatch.setattr(c.db, "get_config_by_id", bank)
    class Provider:
        async def set_enabled(self, username, enabled):
            c.effects.append(("remote_toggle", username, enabled))
        async def rename_user(self, username, new_name):
            c.effects.append(("remote_rename", username, new_name))
        async def revoke_credentials(self, username):
            c.effects.append(("remote_revoke", username))
            return SimpleNamespace(subscription_url="https://sub.example.invalid/p08-replaced")
    def provider(server):
        c.effects.append(("provider", server["id"]))
        return Provider()
    monkeypatch.setattr(c.web, "get_provider", provider)
    for name in ("set_custom_config_enabled", "rename_custom_config", "set_custom_config_auto_renew",
                 "update_custom_config_subscription_url", "set_config_disabled"):
        real = getattr(c.db, name)
        def observe(*args, _name=name, _real=real, **kwargs):
            c.effects.append((_name, args))
            return _real(*args, **kwargs)
        monkeypatch.setattr(c.db, name, observe)
    before = dump(c.db)
    sibling = dict(c.original["get_custom_config_by_id"](c.sibling))
    async def request():
        path = (f"/api/user-configs/{c.cid}/disable" if action == "bank-disable"
                else f"/api/custom-configs/{c.custom}/{action}")
        body = {"rename": {"new_name": "p08_renamed"}, "auto-renew": {"enabled": True},
                "bank-disable": {"disabled": True}}.get(action, {})
        cookie = session_cookie(c.web.ADMIN_PANEL_SECRET, 1, "owner", "owner")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=c.web.app, raise_app_exceptions=False),
                                     base_url="http://panel.test") as client:
            return await client.post(path, json=body, headers={"Cookie": "panel_session=" + cookie})
    response = asyncio.run(request())
    if marker == "composite":
        assert response.status_code == 403 and response.json() == {"detail": "composite_unsupported"}
        assert not c.effects and dump(c.db) == before, "web management crossed provider/SQL/history/audit boundary"
        assert "https://sub.example.invalid/custom" not in response.text + caplog.text
        asyncio.run(request())
        assert not c.effects and dump(c.db) == before
    else:
        assert response.status_code == 200, response.text
        row = dict(c.original["get_custom_config_by_id"](c.custom))
        if action == "toggle":
            assert row["enabled"] == 0 and ("remote_toggle", "alpha", False) in c.effects
        elif action == "rename":
            assert row["display_name"] == "p08_renamed" and ("remote_rename", "alpha", "p08_renamed") in c.effects
        elif action == "auto-renew":
            assert row["auto_renew"] == 1 and not any(e[0] == "provider" for e in c.effects)
        elif action == "cut-access":
            assert row["subscription_url"] == "https://sub.example.invalid/p08-replaced"
            assert ("remote_revoke", "alpha") in c.effects
        else:
            assert original_bank(c.cid)["is_disabled"] == 1
        logs, count = c.db.get_admin_logs()
        assert count == len(logs) == 1 and logs[0]["admin_id"] == 1
        assert dict(c.original["get_custom_config_by_id"](c.sibling)) == sibling


@pytest.mark.parametrize("marker", ["composite", "legacy", None])
@pytest.mark.parametrize("shape", ["single", "secondary"])
def test_change_tier_admission_before_wipe(initial_supply, monkeypatch, marker, shape):
    c = initial_supply
    c.db.update_reseller_tier("gold", is_enabled=1, has_dedicated_bot=0, has_web_panel=0, has_miniapp=0)
    c.db.set_user_reseller_tier(OWNER, "silver", 10)
    c.db.add_wallet_credit(OWNER, 777)
    project(c, monkeypatch, marker)
    wiped = []
    real = c.db.wipe_agent_state
    def wipe(*args, **kwargs):
        wiped.append((args, kwargs))
        return real(*args, **kwargs)
    monkeypatch.setattr(c.db, "wipe_agent_state", wipe)
    body = {"tier_code": "gold", "panel_server_id": c.panel}
    if shape == "single":
        body.update(supply_product_id=c.p, supply_qty=4)
    else:
        body["supply_items"] = [{"product_id": c.sibling, "quantity": 2}, {"product_id": c.p, "quantity": 4}]
    c.events.clear()
    c.effects.clear()
    before, fsm = dump(c.db), c.fsm()
    response = http(c, "POST", f"/api/users/{OWNER}/change-reseller-tier", body)
    if marker == "composite":
        assert response.status_code == 403 and response.json() == {"detail": "composite_unsupported"}
        assert not wiped and not c.events and not c.effects, "composite tier change reached state wipe or supply effects"
        assert dump(c.db) == before and c.fsm() == fsm and not c.messages
    else:
        assert response.status_code == 200, response.text
        assert wiped == [((OWNER,), {})]
        assert c.db.get_wallet_credit(OWNER) == 777
        # Existing compact allocation decoding retains only the primary item.
        assert c.db.get_reseller_product_credit(OWNER, c.p) == (4 if shape == "single" else 0)
        assert c.db.get_reseller_product_credit(OWNER, c.sibling) == (2 if shape == "secondary" else 0)
        rid = response.json()["request_id"]
        assert c.db.get_reseller_request(rid)["status"] == "completed"
