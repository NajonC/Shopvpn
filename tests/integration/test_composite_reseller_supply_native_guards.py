"""T050-CG-P03 (sensitive): reseller main_db fixed_product, native inventory SQL, and Mini App overview guards."""
import asyncio
import sqlite3
from pathlib import Path
import pytest

from tests._harness.legacy_bot import (
    FakeCallbackQuery,
    FakeMessage,
    FakeUser,
    TelegramLog,
    find_handler,
    make_state,
    use_synthetic_bot_settings,
)

use_synthetic_bot_settings()

import database
import handlers_user
import reseller_auto_provision
from composite import migrations
from tests.characterization.test_unsupported_surfaces import (
    FakeRemote,
    OWNER,
    TENANT_TOKEN,
    _call,
    _load_miniapp,
    _reseller,
)
from tests.integration.test_composite_ai_catalog_legacy import dump

RESELLER_OWNER = 5001
OTHER_USER = 5002
CUSTOMER = 7001


def _table_columns(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _open_main_db(tmp_path: Path, *, migrated: bool) -> database.Database:
    db_path = tmp_path / "main.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    if migrated:
        db.close()
        pre_upgrade = tmp_path / "pre_upgrade"
        pre_upgrade.mkdir()
        migrations.migrate(
            migrations.AuthorizedPaths(
                main=db_path,
                tenants=(),
                fsm=(),
                pre_upgrade_dir=pre_upgrade,
                base_dir=tmp_path,
            ),
            expected_release="001-composite-subscriptions-p3",
        )
        db = database.Database(str(db_path))
        assert "service_kind" in _table_columns(db, "products")
        assert "service_kind" not in _table_columns(db, "reseller_product_credit")
    else:
        assert "service_kind" not in _table_columns(db, "products")
        assert "service_kind" not in _table_columns(db, "reseller_product_credit")
    return db


def _mark_product_composite(db: database.Database, product_id: int) -> None:
    with db._get_conn() as conn:
        cur = conn.execute(
            "UPDATE products SET service_kind='composite' WHERE id=?",
            (product_id,),
        )
        assert cur.rowcount == 1


def _setup_two_db_supply(tmp_path: Path, monkeypatch, *, migrated: bool):
    main_db = _open_main_db(tmp_path, migrated=migrated)
    monkeypatch.setattr(reseller_auto_provision, "MAIN_DB_PATH", main_db.db_path)
    remote = FakeRemote()
    servers: list[int] = []

    def _get_provider(server):
        servers.append(server["id"])
        return remote

    monkeypatch.setattr(reseller_auto_provision, "get_provider", _get_provider)

    local_db = _reseller(main_db, tmp_path / "reseller_dbs")
    assert "service_kind" not in _table_columns(local_db, "products")
    assert "service_kind" not in _table_columns(local_db, "orders")
    assert "service_kind" not in _table_columns(local_db, "test_config_plans")

    main_db.add_or_update_user(RESELLER_OWNER, "u5001", "Reseller One")
    main_db.set_reseller_status(RESELLER_OWNER, True)
    main_db.adjust_reseller_credit(RESELLER_OWNER, 50, reason="seed")
    panel_id = main_db.add_panel_server(
        "RP", "3xui", "https://rp.example.invalid", "api-user", "synthetic-pass"
    )
    main_db.update_panel_server(panel_id, used_for_reseller=1)

    mcat = main_db.add_category("Main Supply")
    leg_pid = main_db.add_product(
        mcat,
        "Main Legacy Fixed",
        50000,
        duration_days=60,
        is_auto_provision=True,
        auto_provision_volume_gb=10,
        provision_server_id=panel_id,
    )
    comp_pid = main_db.add_product(
        mcat,
        "SECRET-P3-MAIN-PROD",
        60000,
        duration_days=60,
        is_auto_provision=True,
        auto_provision_volume_gb=10,
        provision_server_id=panel_id,
    )
    if migrated:
        _mark_product_composite(main_db, comp_pid)

    main_db.grant_reseller_product_credit(RESELLER_OWNER, leg_pid, 3)
    main_db.grant_reseller_product_credit(RESELLER_OWNER, comp_pid, 5)

    local_db.add_or_update_user(CUSTOMER, "u7001", "Customer One")
    lcat = local_db.add_category("Tenant Supply")
    lpid1 = local_db.add_product(
        lcat,
        "Tenant Legacy One",
        50000,
        duration_days=60,
        is_auto_provision=True,
        auto_provision_volume_gb=10,
    )
    lpid2 = local_db.add_product(
        lcat,
        "Tenant Legacy Two",
        60000,
        duration_days=60,
        is_auto_provision=True,
        auto_provision_volume_gb=10,
    )
    assert lpid1 == leg_pid and lpid2 == comp_pid
    oid = local_db.create_order(CUSTOMER, lpid1, 50000)
    plan_panel = local_db.add_panel_server(
        "LocalPanel", "marzban", "https://lp.example.invalid", "u", "p"
    )
    plan_id = local_db.create_test_config_plan("Tenant Test Plan", "tst", plan_panel, 512, 12)
    return main_db, local_db, remote, servers, leg_pid, comp_pid, oid, plan_id


# ---------------------------------------------------------------------------
# P3-A: reseller_auto_provision.py main_db fixed_product composite guards
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "auto_product_id",
        "auto_supply_fallback",
        "test_supply_fallback_dict",
        "test_supply_fallback_row",
    ],
)
def test_reseller_auto_provision_fixed_main_db_composite_refused(
    tmp_path, monkeypatch, caplog, path
):
    main_db, local_db, remote, servers, leg_pid, comp_pid, oid, plan_id = _setup_two_db_supply(
        tmp_path, monkeypatch, migrated=True
    )
    try:
        if path == "auto_product_id":
            # supply["product_id"] is LEGACY so ONLY product["id"] resolves to composite main_db row.
            main_db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", leg_pid)
            product = dict(local_db.get_product(comp_pid))
            assert product["id"] == comp_pid
            coro = reseller_auto_provision.provision_auto_config(
                local_db, product, quantity=1, user_id=CUSTOMER, order_id=oid
            )
        elif path == "auto_supply_fallback":
            main_db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", comp_pid)
            product = {**dict(local_db.get_product(leg_pid)), "id": 0}
            coro = reseller_auto_provision.provision_auto_config(
                local_db, product, quantity=1, user_id=CUSTOMER, order_id=oid
            )
        else:
            main_db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", comp_pid)
            plan_row = local_db.get_test_config_plan(plan_id)
            assert isinstance(plan_row, sqlite3.Row)
            plan = dict(plan_row) if path == "test_supply_fallback_dict" else plan_row
            coro = reseller_auto_provision.provision_test_config(
                local_db, plan, user_id=CUSTOMER
            )

        main_before = dump(main_db)
        local_before = dump(local_db)
        with caplog.at_level("WARNING"):
            with pytest.raises(
                reseller_auto_provision.ProvisionError, match="(?i)composite"
            ) as exc_info:
                asyncio.run(coro)

        assert servers == [], "p3 main_db fixed_product composite reached get_provider"
        assert remote.calls == [] and remote.users == {}, "p3 main_db composite reached panel create"
        assert dump(main_db) == main_before, "p3 main_db mutated before composite refusal"
        assert dump(local_db) == local_before, "p3 local_db mutated before composite refusal"
        assert "SECRET-P3-MAIN-PROD" not in str(exc_info.value) + caplog.text, (
            "p3 composite refusal leaked product name"
        )
    finally:
        local_db.close()
        main_db.close()


@pytest.mark.parametrize(
    "control",
    [
        "auto_product_id_legacy",
        "auto_supply_fallback_legacy",
        "test_supply_fallback_legacy",
        "volume_credit_unrelated_composite",
        "premigration_auto_fixed",
        "premigration_test_fixed",
    ],
)
def test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls(
    tmp_path, monkeypatch, control
):
    migrated = not control.startswith("premigration_")
    main_db, local_db, remote, servers, leg_pid, comp_pid, oid, plan_id = _setup_two_db_supply(
        tmp_path, monkeypatch, migrated=migrated
    )
    try:
        if control in ("auto_product_id_legacy", "premigration_auto_fixed"):
            main_db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", None)
            product = dict(local_db.get_product(leg_pid))
            built = asyncio.run(
                reseller_auto_provision.provision_auto_config(
                    local_db, product, quantity=1, user_id=CUSTOMER, order_id=oid
                )
            )
            assert len(built) == 1
            item = built[0]
            assert item["volume_gb"] == 10 and item["duration_days"] == 60
            assert servers == [1]
            assert remote.calls == [("create_user", item["username"], 10, 60)]
            assert main_db.get_reseller_product_credit(RESELLER_OWNER, leg_pid) == 2
            assert main_db.get_reseller_product_credit(RESELLER_OWNER, comp_pid) == 5
            assert main_db.get_reseller_credit(RESELLER_OWNER) == 50
            rows = local_db.get_custom_configs_for_user(CUSTOMER)
            assert len(rows) == 1
            assert (rows[0]["username"], rows[0]["source"], rows[0]["order_id"]) == (
                item["username"],
                "direct_product",
                oid,
            )
        elif control == "auto_supply_fallback_legacy":
            main_db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", leg_pid)
            product = {**dict(local_db.get_product(leg_pid)), "id": 0}
            built = asyncio.run(
                reseller_auto_provision.provision_auto_config(
                    local_db, product, quantity=1, user_id=CUSTOMER, order_id=oid
                )
            )
            assert len(built) == 1
            assert servers == [1]
            assert main_db.get_reseller_product_credit(RESELLER_OWNER, leg_pid) == 2
            assert main_db.get_reseller_product_credit(RESELLER_OWNER, comp_pid) == 5
            assert main_db.get_reseller_credit(RESELLER_OWNER) == 50
        elif control in ("test_supply_fallback_legacy", "premigration_test_fixed"):
            main_db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", leg_pid)
            plan_row = local_db.get_test_config_plan(plan_id)
            item = asyncio.run(
                reseller_auto_provision.provision_test_config(
                    local_db, plan_row, user_id=CUSTOMER
                )
            )
            assert item["volume_gb"] == 0.5 and item["duration_days"] == 0.5
            assert servers == [1]
            assert main_db.get_reseller_product_credit(RESELLER_OWNER, leg_pid) == 2
            assert main_db.get_reseller_product_credit(RESELLER_OWNER, comp_pid) == 5
            assert main_db.get_reseller_credit(RESELLER_OWNER) == 50
            rows = local_db.get_custom_configs_for_user(CUSTOMER)
            assert len(rows) == 1
            assert (rows[0]["username"], rows[0]["source"], rows[0]["product_id"]) == (
                item["username"],
                "test",
                plan_id,
            )
        else:
            # volume_credit with unrelated positive composite product inventory owned in main_db
            main_db.set_reseller_supply_model(RESELLER_OWNER, "volume_credit", None)
            product = dict(local_db.get_product(leg_pid))
            built = asyncio.run(
                reseller_auto_provision.provision_auto_config(
                    local_db, product, quantity=1, user_id=CUSTOMER, order_id=oid
                )
            )
            assert len(built) == 1
            assert main_db.get_reseller_credit(RESELLER_OWNER) == 40
            plan_row = local_db.get_test_config_plan(plan_id)
            t_item = asyncio.run(
                reseller_auto_provision.provision_test_config(
                    local_db, plan_row, user_id=CUSTOMER
                )
            )
            assert t_item["volume_gb"] == 0.5
            assert main_db.get_reseller_credit(RESELLER_OWNER) == 39.5
            assert main_db.get_reseller_product_credit(RESELLER_OWNER, comp_pid) == 5
            assert main_db.get_reseller_product_credit(RESELLER_OWNER, leg_pid) == 3
    finally:
        local_db.close()
        main_db.close()


# ---------------------------------------------------------------------------
# P3-B: database.py:2882 native get_reseller_product_inventory SQL callers
# ---------------------------------------------------------------------------


def _setup_native_inventory_router(tmp_path: Path, *, migrated: bool, mark_composite: bool = True):
    db = _open_main_db(tmp_path, migrated=migrated)
    db.add_or_update_user(RESELLER_OWNER, "u5001", "Reseller One")
    db.add_or_update_user(OTHER_USER, "u5002", "Other Reseller")
    db.set_reseller_status(RESELLER_OWNER, True)
    db.set_reseller_status(OTHER_USER, True)
    db.adjust_reseller_credit(RESELLER_OWNER, 25, reason="seed")
    panel_id = db.add_panel_server(
        "Panel1", "marzban", "https://panel.example.invalid", "user", "pass"
    )
    db.set_reseller_panel(RESELLER_OWNER, panel_id)
    cat = db.add_category("Fixed Cat")
    leg_pid = db.add_product(
        cat,
        "Legacy Fixed",
        80000,
        duration_days=30,
        is_auto_provision=True,
        auto_provision_volume_gb=10,
        provision_server_id=panel_id,
    )
    comp_pid = db.add_product(
        cat,
        "SECRET-P3-COMP-INV",
        90000,
        duration_days=30,
        is_auto_provision=True,
        auto_provision_volume_gb=20,
        provision_server_id=panel_id,
    )
    if migrated and mark_composite:
        _mark_product_composite(db, comp_pid)
    router = handlers_user.create_user_router(db, is_main_bot=True)
    assert type(db).get_reseller_product_inventory is database.Database.get_reseller_product_inventory
    assert type(db).get_product is database.Database.get_product
    return db, router, leg_pid, comp_pid, panel_id


def _inline_callbacks(log: TelegramLog) -> list[str]:
    return [
        btn.callback_data
        for ev in log.events
        if ev.reply_markup and hasattr(ev.reply_markup, "inline_keyboard")
        for row in ev.reply_markup.inline_keyboard
        for btn in row
        if btn.callback_data is not None
    ]


@pytest.mark.parametrize(
    "mode",
    ["mixed_fixed_mode", "all_composite_fixed_mode", "retained_composite_volume_mode"],
)
def test_native_inventory_reseller_panel_open_excludes_real_composite(tmp_path, caplog, mode):
    db, router, leg_pid, comp_pid, _ = _setup_native_inventory_router(
        tmp_path, migrated=True, mark_composite=False
    )
    try:
        if mode == "mixed_fixed_mode":
            db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", leg_pid)
            db.grant_reseller_product_credit(RESELLER_OWNER, leg_pid, 3)
            db.grant_reseller_product_credit(RESELLER_OWNER, comp_pid, 4)
        elif mode == "all_composite_fixed_mode":
            db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", comp_pid)
            db.grant_reseller_product_credit(RESELLER_OWNER, comp_pid, 4)
        else:
            db.set_reseller_supply_model(RESELLER_OWNER, "volume_credit", None)
            db.grant_reseller_product_credit(RESELLER_OWNER, comp_pid, 4)

        native_rows = db.get_reseller_product_inventory(RESELLER_OWNER)
        assert all(isinstance(r, sqlite3.Row) for r in native_rows)
        assert any(int(r["product_id"]) == comp_pid for r in native_rows)
        _mark_product_composite(db, comp_pid)

        before = dump(db)

        async def _run():
            log = TelegramLog()
            msg = FakeMessage(log, RESELLER_OWNER, from_user=FakeUser(RESELLER_OWNER))
            state = make_state(RESELLER_OWNER)
            await state.set_state("preserved")
            fn = find_handler(router, "message", "reseller_panel_open")
            with caplog.at_level("WARNING"):
                await fn(msg, state)
            return log, await state.get_state()

        log, end_state = asyncio.run(_run())
        buttons = _inline_callbacks(log)
        text = "\n".join(ev.text or "" for ev in log.events)

        assert f"reseller_fixed:{comp_pid}" not in buttons, (
            "p3 native reseller_panel_open exposed real composite product button"
        )
        assert "SECRET-P3-COMP-INV" not in text, (
            "p3 native reseller_panel_open exposed composite product name"
        )
        assert "SECRET-P3-COMP-INV" not in caplog.text, (
            "p3 native reseller_panel_open leaked composite product name in logs"
        )
        warn_msgs = [r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"]
        assert any("composite" in m for m in warn_msgs), (
            "p3 native reseller_panel_open missing explicit sanitized composite warning"
        )
        if mode == "mixed_fixed_mode":
            assert f"reseller_fixed:{leg_pid}" in buttons, (
                "p3 mixed reseller_panel_open hid valid legacy fixed product button"
            )
            assert "Legacy Fixed" in text
        elif mode == "all_composite_fixed_mode":
            assert not any(b.startswith("reseller_fixed:") for b in buttons)
            assert "موجودی محصولی ندارید" in text
        else:
            assert not any(b.startswith("reseller_fixed:") for b in buttons)
            assert "25 گیگابایت" in text, (
                "p3 volume_credit panel with only retained composite inventory must render volume panel"
            )
        assert end_state is None
        assert dump(db) == before
    finally:
        db.close()


@pytest.mark.parametrize("supply_model", ["fixed_product", "volume_credit"])
def test_native_inventory_cb_reseller_fixed_product_refuses_real_composite(
    tmp_path, caplog, supply_model
):
    db, router, leg_pid, comp_pid, _ = _setup_native_inventory_router(
        tmp_path, migrated=True, mark_composite=False
    )
    try:
        db.set_reseller_supply_model(
            RESELLER_OWNER,
            supply_model,
            leg_pid if supply_model == "fixed_product" else None,
        )
        db.grant_reseller_product_credit(RESELLER_OWNER, comp_pid, 3)

        native_rows = db.get_reseller_product_inventory(RESELLER_OWNER)
        assert all(isinstance(r, sqlite3.Row) for r in native_rows)
        assert any(int(r["product_id"]) == comp_pid for r in native_rows)
        _mark_product_composite(db, comp_pid)

        before = dump(db)

        async def _run():
            log = TelegramLog()
            msg = FakeMessage(log, RESELLER_OWNER, from_user=FakeUser(RESELLER_OWNER))
            call = FakeCallbackQuery(log, msg.from_user, f"reseller_fixed:{comp_pid}", msg)
            state = make_state(RESELLER_OWNER)
            await state.set_state("preserved")
            await state.update_data(keep=7)
            fn = find_handler(router, "callback_query", "cb_reseller_fixed_product")
            with caplog.at_level("WARNING"):
                with pytest.raises(ValueError, match="^composite_unsupported$"):
                    await fn(call, state)
            assert log.events == [], "p3 native cb_reseller_fixed_product emitted output before refusal"
            assert await state.get_state() == "preserved"
            assert await state.get_data() == {"keep": 7}

        asyncio.run(_run())
        assert dump(db) == before
        assert "SECRET-P3-COMP-INV" not in caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "entry",
    [
        "panel_fixed",
        "panel_volume",
        "pick_legacy",
        "premigration_panel",
        "premigration_pick",
    ],
)
def test_native_inventory_legacy_and_premigration_controls(tmp_path, caplog, entry):
    migrated = not entry.startswith("premigration_")
    db, router, leg_pid, comp_pid, panel_id = _setup_native_inventory_router(
        tmp_path, migrated=migrated
    )
    try:
        if entry in ("panel_fixed", "premigration_panel"):
            db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", leg_pid)
            db.grant_reseller_product_credit(RESELLER_OWNER, leg_pid, 3)
            if migrated:
                db.grant_reseller_product_credit(OTHER_USER, comp_pid, 5)
        elif entry == "panel_volume":
            db.set_reseller_supply_model(RESELLER_OWNER, "volume_credit", None)
            db.grant_reseller_product_credit(OTHER_USER, comp_pid, 5)
        else:
            db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", leg_pid)
            db.grant_reseller_product_credit(RESELLER_OWNER, leg_pid, 3)
            if migrated:
                db.grant_reseller_product_credit(RESELLER_OWNER, comp_pid, 4)

        before = dump(db)

        async def _run():
            log = TelegramLog()
            msg = FakeMessage(log, RESELLER_OWNER, from_user=FakeUser(RESELLER_OWNER))
            state = make_state(RESELLER_OWNER)
            await state.set_state("preserved")
            with caplog.at_level("WARNING"):
                if entry in ("panel_fixed", "panel_volume", "premigration_panel"):
                    await find_handler(router, "message", "reseller_panel_open")(msg, state)
                    buttons = _inline_callbacks(log)
                    text = "\n".join(ev.text or "" for ev in log.events)
                    if entry == "panel_volume":
                        assert not any(b.startswith("reseller_fixed:") for b in buttons)
                        assert "25 گیگابایت" in text
                    else:
                        assert f"reseller_fixed:{leg_pid}" in buttons
                        assert "Legacy Fixed" in text
                    warn_msgs = [
                        r.getMessage().lower() for r in caplog.records if r.levelname == "WARNING"
                    ]
                    assert not any("composite" in m for m in warn_msgs), (
                        "p3 legacy reseller_panel_open emitted spurious composite warning"
                    )
                    assert await state.get_state() is None
                else:
                    call = FakeCallbackQuery(
                        log, msg.from_user, f"reseller_fixed:{leg_pid}", msg
                    )
                    await find_handler(router, "callback_query", "cb_reseller_fixed_product")(
                        call, state
                    )
                    assert str(await state.get_state()).endswith(":waiting_fixed_product_username")
                    assert await state.get_data() == {
                        "fixed_product_id": leg_pid,
                        "panel_server_id": panel_id,
                    }
                    assert any("Legacy Fixed" in (ev.text or "") for ev in log.events)

        asyncio.run(_run())
        assert dump(db) == before
    finally:
        db.close()


# ---------------------------------------------------------------------------
# P3-C: miniapp/server.py:470 api_reseller_overview retained composite inventory
# ---------------------------------------------------------------------------


def _setup_native_overview(tmp_path, tmp_path_factory, monkeypatch, *, migrated: bool):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    main_db = _open_main_db(tmp_path, migrated=migrated)
    monkeypatch.setattr(server, "main_db", main_db)
    tenant = _reseller(main_db, tmp_path / "reseller_dbs")
    main_db.set_reseller_miniapp_enabled(1, True)
    main_db.add_or_update_user(RESELLER_OWNER, "u5001", "Reseller One")
    main_db.add_or_update_user(OTHER_USER, "u5002", "Other Reseller")
    main_db.set_reseller_status(RESELLER_OWNER, True)
    main_db.set_reseller_status(OTHER_USER, True)
    main_db.adjust_reseller_credit(RESELLER_OWNER, 12, reason="seed")

    cat = main_db.add_category("Overview Cat")
    leg_pid = main_db.add_product(
        cat, "Legacy Overview", 70000, is_auto_provision=True, auto_provision_volume_gb=10
    )
    comp_pid = main_db.add_product(
        cat, "SECRET-P3-OV-COMP", 90000, is_auto_provision=True, auto_provision_volume_gb=20
    )
    if migrated:
        _mark_product_composite(main_db, comp_pid)

    auth_calls = []
    real_upsert = database.Database.add_or_update_user

    def _observe_upsert(self_db, *args, **kwargs):
        res = real_upsert(self_db, *args, **kwargs)
        auth_calls.append((args, kwargs, self_db.db_path, dump(self_db), dump(main_db)))
        return res

    monkeypatch.setattr(database.Database, "add_or_update_user", _observe_upsert)
    assert type(main_db).get_reseller_product_inventory is database.Database.get_reseller_product_inventory
    assert type(main_db).get_product is database.Database.get_product
    return server, main_db, tenant, leg_pid, comp_pid, auth_calls


@pytest.mark.parametrize(
    "scenario",
    [
        "volume_credit_retained_positive_composite",
        "fixed_product_native_positive_composite_inventory",
    ],
)
def test_native_reseller_overview_retained_composite_inventory_refused(
    tmp_path, tmp_path_factory, monkeypatch, caplog, scenario
):
    server, main_db, tenant, leg_pid, comp_pid, auth_calls = _setup_native_overview(
        tmp_path, tmp_path_factory, monkeypatch, migrated=True
    )
    try:
        if scenario == "volume_credit_retained_positive_composite":
            # Grant composite inventory under fixed_product, then switch to volume_credit.
            main_db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", comp_pid)
            main_db.set_reseller_product_credit(RESELLER_OWNER, comp_pid, 5)
            main_db.set_reseller_product_credit(RESELLER_OWNER, leg_pid, 3)
            main_db.set_reseller_supply_model(RESELLER_OWNER, "volume_credit", None)
        else:
            # Configured fixed_product_main_id is LEGACY; positive inventory includes real composite.
            main_db.set_reseller_supply_model(RESELLER_OWNER, "fixed_product", leg_pid)
            main_db.set_reseller_product_credit(RESELLER_OWNER, leg_pid, 2)
            main_db.set_reseller_product_credit(RESELLER_OWNER, comp_pid, 4)

        auth_calls.clear()
        main_before = dump(main_db)
        tenant_before = dump(tenant)
        with caplog.at_level("WARNING"):
            code, result = _call(
                server,
                "GET",
                "/api/reseller/overview?b=1",
                token=TENANT_TOKEN,
                tg_id=RESELLER_OWNER,
            )

        assert code != 500, f"unexpected HTTP 500: {result}"
        assert len(auth_calls) == 0, (
            "p3 native api_reseller_overview executed auth upsert before composite refusal"
        )
        assert dump(main_db) == main_before, "p3 overview mutated main_db before composite refusal"
        assert dump(tenant) == tenant_before, "p3 overview mutated tenant DB before composite refusal"
        assert code == 403 and result == {"detail": "composite_unsupported"}, (
            f"p3 native api_reseller_overview must refuse retained composite inventory: {code} {result}"
        )
        assert "SECRET-P3-OV-COMP" not in str(result) + caplog.text
    finally:
        tenant.close()
        main_db.close()


@pytest.mark.parametrize(
    "control",
    [
        "volume_credit_unrelated_and_foreign_composite",
        "volume_credit_retained_legacy_inventory",
        "premigration_volume_retained_legacy_inventory",
        "invalid_sig_volume_retained_composite",
        "foreign_owner_volume_retained_composite",
    ],
)
def test_native_reseller_overview_controls_and_nondisclosure(
    tmp_path, tmp_path_factory, monkeypatch, control
):
    migrated = control != "premigration_volume_retained_legacy_inventory"
    server, main_db, tenant, leg_pid, comp_pid, auth_calls = _setup_native_overview(
        tmp_path, tmp_path_factory, monkeypatch, migrated=migrated
    )
    try:
        main_db.set_reseller_supply_model(RESELLER_OWNER, "volume_credit", None)
        if control == "volume_credit_unrelated_and_foreign_composite":
            main_db.set_reseller_product_credit(OTHER_USER, comp_pid, 9)
        elif control in (
            "volume_credit_retained_legacy_inventory",
            "premigration_volume_retained_legacy_inventory",
        ):
            main_db.set_reseller_product_credit(RESELLER_OWNER, leg_pid, 4)
            if migrated:
                main_db.set_reseller_product_credit(OTHER_USER, comp_pid, 9)
        else:
            main_db.set_reseller_product_credit(RESELLER_OWNER, comp_pid, 5)

        auth_calls.clear()
        main_before = dump(main_db)
        tenant_before = dump(tenant)

        if control == "invalid_sig_volume_retained_composite":
            code, result = _call(
                server,
                "GET",
                "/api/reseller/overview?b=1",
                init_data="synthetic-invalid-signature",
            )
            assert code == 401 and result == {"detail": "initData نامعتبر است."}
            assert auth_calls == []
            assert dump(main_db) == main_before and dump(tenant) == tenant_before
            return

        if control == "foreign_owner_volume_retained_composite":
            code, result = _call(
                server,
                "GET",
                "/api/reseller/overview?b=1",
                token=TENANT_TOKEN,
                tg_id=OTHER_USER,
            )
            assert code == 403 and result == {
                "detail": "این داشبورد فقط برای مالک نمایندگی است."
            }
            return

        code, result = _call(
            server,
            "GET",
            "/api/reseller/overview?b=1",
            token=TENANT_TOKEN,
            tg_id=RESELLER_OWNER,
        )
        assert code == 200, f"p3 permitted volume_credit overview failed: {code} {result}"
        assert len(auth_calls) == 1 and auth_calls[0][2] == tenant.db_path
        assert dump(main_db) == auth_calls[0][4] and dump(tenant) == auth_calls[0][3]
        assert result["supply"] == {
            "model": "volume_credit",
            "credit_gb": 12,
            "fixed_product_id": None,
        }
        expected_inv = (
            []
            if control == "volume_credit_unrelated_and_foreign_composite"
            else [{"product_id": leg_pid, "qty": 4, "name": "Legacy Overview"}]
        )
        assert result["inventory"] == expected_inv
    finally:
        tenant.close()
        main_db.close()
