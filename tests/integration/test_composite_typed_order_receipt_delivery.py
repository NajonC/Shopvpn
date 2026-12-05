"""T050-CG-P05 (sensitive): Typed order associations at receipt & delivery callers.

Covers:
1. miniapp/server.py:3779 api_order_receipt (custom_product_id & renewal target/product,
   refused before independent auth write, photo.read(), send_photo_to_admins, and
   receipt/admin-message persistence).
2. handlers_user.py:1560 receive_receipt and handlers_user.py:5127
   reseller_request_receipt_catch (products.service_kind, custom_product_id, and
   renewal target/product with orders.service_kind='legacy', refused before
   set_order_receipt, admin notification/persistence, FSM clear, or topup fallback).
3. config_delivery.py:133 deliver_config_to_user (native products.service_kind,
   custom_product_id, and renewal target/product when product_id == 0, refused before
   QR generation, Telegram delivery, fetch_individual_links, or summary text).
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import starlette.datastructures

from tests._harness.legacy_bot import (
    FakeFile,
    FakeMessage,
    FakeUser,
    RecordingBot,
    TelegramLog,
    find_handler,
    make_state,
    use_synthetic_bot_settings,
)

use_synthetic_bot_settings()

import config_delivery
import database
import handlers_user
from composite import migrations
from tests.characterization.test_unsupported_surfaces import (
    MAIN_TOKEN,
    OWNER,
    _call,
    _load_miniapp,
)
from tests.integration.test_composite_ai_catalog_legacy import dump

USER = 5101
OTHER_USER = 5102


def _table_columns(db: database.Database, table: str) -> set[str]:
    with db._get_conn() as conn:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _open_main_db(
    tmp_path: Path,
    *,
    migrated: bool,
    add_ccp_service_kind: bool = False,
    add_cc_service_kind: bool = False,
    add_cfg_service_kind: bool = False,
) -> database.Database:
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
            expected_release="001-composite-subscriptions-p5",
        )
        db = database.Database(str(db_path))
        assert "service_kind" in _table_columns(db, "products")
        assert "service_kind" in _table_columns(db, "orders")
        assert "service_kind" in _table_columns(db, "test_config_plans")
        assert "service_kind" not in _table_columns(db, "configs")
        assert "service_kind" not in _table_columns(db, "custom_configs")
        assert "service_kind" not in _table_columns(db, "custom_config_products")
        with db._get_conn() as conn:
            if add_ccp_service_kind:
                conn.execute(
                    "ALTER TABLE custom_config_products "
                    "ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
                )
            if add_cc_service_kind:
                conn.execute(
                    "ALTER TABLE custom_configs "
                    "ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
                )
            if add_cfg_service_kind:
                conn.execute(
                    "ALTER TABLE configs "
                    "ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
                )
    else:
        for tbl in ("products", "orders", "test_config_plans", "configs", "custom_configs", "custom_config_products"):
            assert "service_kind" not in _table_columns(db, tbl)
    db.add_or_update_user(USER, "u5101", "Buyer")
    db.add_or_update_user(OTHER_USER, "u5102", "Other")
    return db


def _mark_composite(db: database.Database, table: str, row_id: int) -> None:
    with db._get_conn() as conn:
        cur = conn.execute(
            f"UPDATE {table} SET service_kind='composite' WHERE id=?",
            (row_id,),
        )
        assert cur.rowcount == 1


def _seed_panel_and_cat(db: database.Database) -> tuple[int, int]:
    sid = db.add_panel_server(
        "SyntheticPanel", "3xui", "https://panel.example.invalid", "fake-user", "fake-pass"
    )
    db.update_panel_server(sid, used_for_custom_config=1, used_for_test_config=1)
    cat = db.add_category("VPN")
    return sid, cat


def _assign_bank_config(
    db: database.Database,
    user_id: int,
    product_id: int,
    link: str,
) -> int:
    db.add_configs(product_id, [link])
    taken = db.take_unused_config(product_id, user_id)
    assert taken is not None
    return taken["id"]


def _seed_composite_order(
    tmp_path: Path,
    mode: str,
    *,
    owner_user: int = USER,
) -> tuple[database.Database, int, str]:
    """Build a real migrated DB where orders.service_kind='legacy' and only the target association is composite."""
    db = _open_main_db(
        tmp_path,
        migrated=True,
        add_ccp_service_kind=mode in ("custom_product", "renewal_custom_product"),
        add_cc_service_kind=(mode == "renewal_custom_row"),
        add_cfg_service_kind=(mode == "renewal_bank_row"),
    )
    sid, cat = _seed_panel_and_cat(db)
    canary = f"SECRET-P5-{mode.upper()}"

    if mode == "ordinary_product":
        pid = db.add_product(cat, canary, 100_000)
        _mark_composite(db, "products", pid)
        oid = db.create_order(owner_user, pid, 100_000)
    elif mode == "custom_product":
        leg_pid = db.add_product(cat, "Legacy Catalog Decoy", 100_000)
        cpid = db.create_custom_config_product(canary, sid, flat_price_per_gb=10_000)
        assert cpid == leg_pid, "decoy legacy catalog product shares numeric id"
        _mark_composite(db, "custom_config_products", cpid)
        oid = db.create_custom_config_order(
            owner_user, 10, "p5_custom_u", sid, 100_000, custom_product_id=cpid
        )
    elif mode == "renewal_custom_product":
        leg_pid = db.add_product(cat, "Legacy Catalog Decoy", 100_000)
        leg_tpid = db.create_test_config_plan("Legacy Test Decoy", "lt", sid, 100, 2)
        cpid = db.create_custom_config_product(canary, sid, flat_price_per_gb=10_000)
        assert cpid == leg_pid == leg_tpid
        _mark_composite(db, "custom_config_products", cpid)
        _assign_bank_config(db, owner_user, leg_pid, "https://sub.example.invalid/legacy-bank-decoy")
        cc_id = db.add_custom_config(
            owner_user,
            sid,
            "p5_ren_cc",
            10,
            30,
            f"https://sub.example.invalid/{canary}",
            source="custom_config",
            product_id=cpid,
        )
        oid = db.create_renewal_order(owner_user, "custom", cc_id, "time", 0, 30, 50_000)
    elif mode == "renewal_custom_test_plan":
        leg_cpid = db.create_custom_config_product("Legacy CCP Decoy", sid, flat_price_per_gb=10_000)
        tpid = db.create_test_config_plan(canary, "ct", sid, 100, 2)
        assert tpid == leg_cpid, "decoy legacy custom_config_products shares numeric id"
        _mark_composite(db, "test_config_plans", tpid)
        cc_id = db.add_custom_config(
            owner_user,
            sid,
            "p5_ren_test",
            1,
            1,
            f"https://sub.example.invalid/{canary}",
            source="test",
            product_id=tpid,
        )
        oid = db.create_renewal_order(owner_user, "custom", cc_id, "time", 0, 30, 50_000)
    elif mode == "renewal_custom_row":
        leg_cpid = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=10_000)
        cc_id = db.add_custom_config(
            owner_user,
            sid,
            "p5_ren_row",
            10,
            30,
            f"https://sub.example.invalid/{canary}",
            source="custom_config",
            product_id=leg_cpid,
        )
        _mark_composite(db, "custom_configs", cc_id)
        oid = db.create_renewal_order(owner_user, "custom", cc_id, "time", 0, 30, 50_000)
    elif mode == "renewal_bank_product":
        pid = db.add_product(cat, canary, 100_000)
        _mark_composite(db, "products", pid)
        cfg_id = _assign_bank_config(db, owner_user, pid, f"https://sub.example.invalid/{canary}")
        leg_cpid = db.create_custom_config_product("Legacy CCP Decoy", sid, flat_price_per_gb=10_000)
        decoy_cc = db.add_custom_config(
            owner_user,
            sid,
            "p5_cc_decoy",
            5,
            30,
            "https://sub.example.invalid/legacy-cc-decoy",
            source="custom_config",
            product_id=leg_cpid,
        )
        assert decoy_cc == cfg_id
        oid = db.create_renewal_order(owner_user, "config", cfg_id, "time", 0, 30, 50_000)
    elif mode == "renewal_bank_row":
        leg_pid = db.add_product(cat, "Legacy Bank Plan", 100_000)
        cfg_id = _assign_bank_config(db, owner_user, leg_pid, f"https://sub.example.invalid/{canary}")
        _mark_composite(db, "configs", cfg_id)
        oid = db.create_renewal_order(owner_user, "config", cfg_id, "time", 0, 30, 50_000)
    else:
        db.close()
        raise AssertionError(f"Unknown mode: {mode}")

    order = db.get_order(oid)
    assert order["service_kind"] == "legacy"
    if mode != "ordinary_product":
        assert order["product_id"] == 0
    return db, oid, canary


def _seed_legacy_collision_order(
    tmp_path: Path,
    case: str,
    *,
    owner_user: int = USER,
) -> tuple[database.Database, int]:
    """Build a real migrated DB where the targeted association is legacy while colliding tables are composite."""
    db = _open_main_db(
        tmp_path,
        migrated=True,
        add_ccp_service_kind=True,
    )
    sid, cat = _seed_panel_and_cat(db)

    if case == "ordinary_legacy_with_composite_sibling":
        comp_pid = db.add_product(cat, "SECRET-P5-SIBLING-COMP", 120_000)
        _mark_composite(db, "products", comp_pid)
        leg_pid = db.add_product(cat, "Legacy Plan", 100_000)
        oid = db.create_order(owner_user, leg_pid, 100_000)
    elif case == "custom_product_collision_with_composite_catalog":
        comp_pid = db.add_product(cat, "SECRET-P5-COLLIDE-PROD", 120_000)
        _mark_composite(db, "products", comp_pid)
        leg_cpid = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=10_000)
        assert leg_cpid == comp_pid
        oid = db.create_custom_config_order(
            owner_user, 10, "leg_custom_u", sid, 100_000, custom_product_id=leg_cpid
        )
    elif case == "renewal_custom_collision_with_composite_catalog_and_testplan_and_bank":
        comp_pid = db.add_product(cat, "SECRET-P5-COLLIDE-PROD", 120_000)
        _mark_composite(db, "products", comp_pid)
        comp_tpid = db.create_test_config_plan("SECRET-P5-COLLIDE-TEST", "ct", sid, 100, 2)
        _mark_composite(db, "test_config_plans", comp_tpid)
        leg_cpid = db.create_custom_config_product("Legacy CCP", sid, flat_price_per_gb=10_000)
        assert leg_cpid == comp_pid == comp_tpid
        comp_cfg_id = _assign_bank_config(
            db, owner_user, comp_pid, "https://sub.example.invalid/SECRET-P5-COLLIDE-BANK"
        )
        cc_id = db.add_custom_config(
            owner_user,
            sid,
            "leg_ren_cc",
            10,
            30,
            "https://sub.example.invalid/legacy-cc",
            source="custom_config",
            product_id=leg_cpid,
        )
        assert cc_id == comp_cfg_id
        oid = db.create_renewal_order(owner_user, "custom", cc_id, "time", 0, 30, 50_000)
    elif case == "renewal_test_collision_with_composite_custom_product":
        comp_cpid = db.create_custom_config_product("SECRET-P5-COLLIDE-CCP", sid, flat_price_per_gb=10_000)
        _mark_composite(db, "custom_config_products", comp_cpid)
        leg_tpid = db.create_test_config_plan("Legacy Test Plan", "lt", sid, 100, 2)
        assert leg_tpid == comp_cpid
        cc_id = db.add_custom_config(
            owner_user,
            sid,
            "leg_ren_test",
            1,
            1,
            "https://sub.example.invalid/legacy-test",
            source="test",
            product_id=leg_tpid,
        )
        oid = db.create_renewal_order(owner_user, "custom", cc_id, "time", 0, 30, 50_000)
    elif case == "renewal_bank_collision_with_composite_custom_config":
        leg_pid = db.add_product(cat, "Legacy Bank Plan", 100_000)
        comp_cpid = db.create_custom_config_product("SECRET-P5-COLLIDE-CCP", sid, flat_price_per_gb=10_000)
        _mark_composite(db, "custom_config_products", comp_cpid)
        comp_cc_id = db.add_custom_config(
            owner_user,
            sid,
            "comp_cc_collide",
            10,
            30,
            "https://sub.example.invalid/SECRET-P5-COLLIDE-CC",
            source="custom_config",
            product_id=comp_cpid,
        )
        cfg_id = _assign_bank_config(db, owner_user, leg_pid, "https://sub.example.invalid/legacy-bank")
        assert cfg_id == comp_cc_id
        oid = db.create_renewal_order(owner_user, "config", cfg_id, "time", 0, 30, 50_000)
    else:
        db.close()
        raise AssertionError(f"Unknown collision case: {case}")

    return db, oid


def _bind_miniapp_spies(server, db: database.Database, monkeypatch):
    monkeypatch.setattr(server, "main_db", db)

    auth_calls: list[tuple] = []
    real_upsert = database.Database.add_or_update_user

    def _observe_upsert(self_db, *args, **kwargs):
        res = real_upsert(self_db, *args, **kwargs)
        auth_calls.append((args, kwargs))
        return res

    monkeypatch.setattr(database.Database, "add_or_update_user", _observe_upsert)

    photo_reads: list[int] = []
    real_read = starlette.datastructures.UploadFile.read

    async def _observe_read(self, size: int = -1):
        photo_reads.append(size)
        return await real_read(self, size)

    monkeypatch.setattr(starlette.datastructures.UploadFile, "read", _observe_read)

    send_calls: list[tuple] = []

    async def _fake_send(db_arg, token, caption, markup, photo, filename, content_type):
        assert db_arg is db and token == MAIN_TOKEN
        send_calls.append((caption, markup, photo, filename, content_type))
        return "synthetic-receipt-file", 1, [(OWNER, 77)]

    monkeypatch.setattr(server, "send_photo_to_admins", _fake_send)
    return auth_calls, photo_reads, send_calls


# ===========================================================================
# 1. miniapp/server.py:3779 api_order_receipt
# ===========================================================================


@pytest.mark.parametrize(
    "mode",
    [
        "custom_product",
        "renewal_custom_product",
        "renewal_custom_test_plan",
        "renewal_custom_row",
        "renewal_bank_product",
        "renewal_bank_row",
    ],
)
def test_miniapp_order_receipt_typed_associations_composite_refused(
    tmp_path, tmp_path_factory, monkeypatch, caplog, mode
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    db, oid, canary = _seed_composite_order(tmp_path, mode)
    try:
        auth_calls, photo_reads, send_calls = _bind_miniapp_spies(server, db, monkeypatch)
        before = dump(db)
        with caplog.at_level("WARNING"):
            code, result = _call(
                server,
                "POST",
                f"/api/orders/{oid}/receipt",
                token=MAIN_TOKEN,
                tg_id=USER,
                files={"photo": ("receipt.jpg", b"synthetic-receipt-bytes", "image/jpeg")},
            )
        assert code == 403 and "composite" in result["detail"].lower(), (code, result)
        assert auth_calls == [], f"auth upsert ran before refusal: {auth_calls}"
        assert photo_reads == [], f"photo.read() ran before refusal: {photo_reads}"
        assert send_calls == [], f"send_photo_to_admins ran before refusal: {send_calls}"
        assert dump(db) == before
        order = db.get_order(oid)
        assert (order["receipt_file_id"], order["admin_chat_id"], order["admin_message_id"]) == (
            None,
            None,
            None,
        )
        assert "SECRET-P5-" not in str(result) + caplog.text
        assert canary not in str(result) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "case",
    [
        "custom_product_collision_with_composite_catalog",
        "renewal_custom_collision_with_composite_catalog_and_testplan_and_bank",
        "renewal_test_collision_with_composite_custom_product",
        "renewal_bank_collision_with_composite_custom_config",
        "premigration_custom_and_renewals",
        "invalid_signature_no_disclosure",
        "foreign_owner_composite_custom_no_disclosure",
        "foreign_owner_composite_bank_renewal_no_disclosure",
        "renewal_foreign_target_no_disclosure",
    ],
)
def test_miniapp_order_receipt_typed_controls_and_nondisclosure(
    tmp_path, tmp_path_factory, monkeypatch, caplog, case
):
    server = _load_miniapp(tmp_path_factory.getbasetemp())
    if case == "premigration_custom_and_renewals":
        db = _open_main_db(tmp_path, migrated=False)
        try:
            sid, cat = _seed_panel_and_cat(db)
            leg_pid = db.add_product(cat, "Premig Bank", 100_000)
            leg_cpid = db.create_custom_config_product("Premig CCP", sid, flat_price_per_gb=10_000)
            leg_tpid = db.create_test_config_plan("Premig Test", "pt", sid, 100, 2)
            cfg_id = _assign_bank_config(db, USER, leg_pid, "https://sub.example.invalid/premig-bank")
            cc_custom = db.add_custom_config(
                USER, sid, "premig_cc", 10, 30, "https://sub.example.invalid/premig-cc",
                source="custom_config", product_id=leg_cpid,
            )
            cc_test = db.add_custom_config(
                USER, sid, "premig_test", 1, 1, "https://sub.example.invalid/premig-test",
                source="test", product_id=leg_tpid,
            )
            oids = [
                db.create_custom_config_order(USER, 10, "premig_u", sid, 100_000, custom_product_id=leg_cpid),
                db.create_renewal_order(USER, "custom", cc_custom, "time", 0, 30, 50_000),
                db.create_renewal_order(USER, "custom", cc_test, "time", 0, 30, 50_000),
                db.create_renewal_order(USER, "config", cfg_id, "time", 0, 30, 50_000),
            ]
            auth_calls, photo_reads, send_calls = _bind_miniapp_spies(server, db, monkeypatch)
            for oid in oids:
                code, result = _call(
                    server,
                    "POST",
                    f"/api/orders/{oid}/receipt",
                    token=MAIN_TOKEN,
                    tg_id=USER,
                    files={"photo": ("receipt.jpg", b"premig-receipt", "image/jpeg")},
                )
                assert code == 200 and result == {"status": "sent"}
                order = db.get_order(oid)
                assert (order["receipt_file_id"], order["admin_chat_id"], order["admin_message_id"]) == (
                    "synthetic-receipt-file",
                    OWNER,
                    77,
                )
            assert len(photo_reads) == 4 and len(send_calls) == 4 and len(auth_calls) == 4
        finally:
            db.close()
        return

    if case == "invalid_signature_no_disclosure":
        db, oid, canary = _seed_composite_order(tmp_path, "renewal_bank_product")
        try:
            auth_calls, photo_reads, send_calls = _bind_miniapp_spies(server, db, monkeypatch)
            before = dump(db)
            code, result = _call(
                server,
                "POST",
                f"/api/orders/{oid}/receipt",
                init_data="user=%7B%22id%22%3A5101%7D&hash=deadbeef",
                files={"photo": ("receipt.jpg", b"synthetic-receipt", "image/jpeg")},
            )
            assert code == 401
            assert "composite" not in str(result).lower() and canary not in str(result)
            assert auth_calls == [] and photo_reads == [] and send_calls == []
            assert dump(db) == before
        finally:
            db.close()
        return

    if case in (
        "foreign_owner_composite_custom_no_disclosure",
        "foreign_owner_composite_bank_renewal_no_disclosure",
    ):
        mode = (
            "custom_product"
            if case == "foreign_owner_composite_custom_no_disclosure"
            else "renewal_bank_product"
        )
        db, oid, canary = _seed_composite_order(tmp_path, mode, owner_user=USER)
        try:
            _, photo_reads, send_calls = _bind_miniapp_spies(server, db, monkeypatch)
            order_before = dict(db.get_order(oid))
            code, result = _call(
                server,
                "POST",
                f"/api/orders/{oid}/receipt",
                token=MAIN_TOKEN,
                tg_id=OTHER_USER,
                files={"photo": ("receipt.jpg", b"synthetic-receipt", "image/jpeg")},
            )
            assert code == 404, (code, result)
            assert "composite" not in str(result).lower() and canary not in str(result)
            assert photo_reads == [] and send_calls == []
            assert dict(db.get_order(oid)) == order_before
        finally:
            db.close()
        return

    if case == "renewal_foreign_target_no_disclosure":
        db = _open_main_db(tmp_path, migrated=True, add_ccp_service_kind=True)
        try:
            sid, cat = _seed_panel_and_cat(db)
            comp_pid = db.add_product(cat, "SECRET-P5-FOR-BANK", 100_000)
            _mark_composite(db, "products", comp_pid)
            foreign_cfg = _assign_bank_config(
                db, OTHER_USER, comp_pid, "https://sub.example.invalid/SECRET-P5-FOR-CFG"
            )
            comp_cpid = db.create_custom_config_product("SECRET-P5-FOR-CCP", sid, flat_price_per_gb=10_000)
            _mark_composite(db, "custom_config_products", comp_cpid)
            foreign_cc = db.add_custom_config(
                OTHER_USER, sid, "for_cc", 10, 30, "https://sub.example.invalid/SECRET-P5-FOR-CC",
                source="custom_config", product_id=comp_cpid,
            )
            oids = [
                db.create_renewal_order(USER, "custom", foreign_cc, "time", 0, 30, 50_000),
                db.create_renewal_order(USER, "config", foreign_cfg, "time", 0, 30, 50_000),
            ]
            auth_calls, photo_reads, send_calls = _bind_miniapp_spies(server, db, monkeypatch)
            for oid in oids:
                code, result = _call(
                    server,
                    "POST",
                    f"/api/orders/{oid}/receipt",
                    token=MAIN_TOKEN,
                    tg_id=USER,
                    files={"photo": ("receipt.jpg", b"foreign-target-receipt", "image/jpeg")},
                )
                assert code == 200 and result == {"status": "sent"}, (code, result)
            assert len(auth_calls) == 2 and len(photo_reads) == 2 and len(send_calls) == 2
        finally:
            db.close()
        return

    db, oid = _seed_legacy_collision_order(tmp_path, case)
    try:
        auth_calls, photo_reads, send_calls = _bind_miniapp_spies(server, db, monkeypatch)
        code, result = _call(
            server,
            "POST",
            f"/api/orders/{oid}/receipt",
            token=MAIN_TOKEN,
            tg_id=USER,
            files={"photo": ("receipt.jpg", b"legacy-receipt", "image/jpeg")},
        )
        assert code == 200 and result == {"status": "sent"}, (code, result)
        assert len(auth_calls) == 1 and len(photo_reads) == 1 and len(send_calls) == 1
        order = db.get_order(oid)
        assert (order["receipt_file_id"], order["admin_chat_id"], order["admin_message_id"]) == (
            "synthetic-receipt-file",
            OWNER,
            77,
        )
        assert "SECRET-P5-" not in send_calls[0][0] + caplog.text
    finally:
        db.close()


# ===========================================================================
# 2. handlers_user.py:1560 receive_receipt & L5127 reseller_request_receipt_catch
# ===========================================================================


async def _invoke_tg_receipt(
    db: database.Database,
    caller: str,
    oid: int | None,
    *,
    user_id: int = USER,
    file_id: str = "synthetic-photo-id",
):
    router = handlers_user.create_user_router(db, is_main_bot=True)
    handler = find_handler(router, "message", caller)
    log = TelegramLog()
    bot = RecordingBot(log)
    msg = FakeMessage(
        log,
        user_id,
        from_user=FakeUser(user_id, f"u{user_id}", "Buyer"),
        photo=[FakeFile(f"{file_id}-small"), FakeFile(file_id)],
    )
    state = make_state(user_id)
    if caller == "receive_receipt":
        await state.set_state("BuyFlow:waiting_receipt")
        await state.update_data(order_id=oid, keep=7)
    return handler, msg, state, bot, log


@pytest.mark.parametrize("caller", ["receive_receipt", "reseller_request_receipt_catch"])
@pytest.mark.parametrize(
    "mode",
    [
        "ordinary_product",
        "custom_product",
        "renewal_custom_product",
        "renewal_custom_test_plan",
        "renewal_custom_row",
        "renewal_bank_product",
        "renewal_bank_row",
    ],
)
def test_telegram_receipt_handlers_typed_associations_composite_refused(
    tmp_path, caplog, caller, mode
):
    db, oid, canary = _seed_composite_order(tmp_path, mode)
    try:
        topup_id = None
        if caller == "reseller_request_receipt_catch":
            topup_id = db.create_topup(USER, 75_000)

        async def _run():
            handler, msg, state, bot, log = await _invoke_tg_receipt(db, caller, oid)
            before = dump(db)
            with caplog.at_level("WARNING"):
                with pytest.raises(ValueError, match="^composite_unsupported$") as err:
                    await handler(msg, state, bot)
            assert dump(db) == before
            assert log.events == []
            order = db.get_order(oid)
            assert (order["receipt_file_id"], order["admin_chat_id"], order["admin_message_id"]) == (
                None,
                None,
                None,
            )
            if caller == "receive_receipt":
                assert await state.get_state() == "BuyFlow:waiting_receipt"
                assert await state.get_data() == {"order_id": oid, "keep": 7}
            else:
                topup = db.get_topup(topup_id)
                assert topup["receipt_file_id"] is None and topup["admin_message_id"] is None
            assert "SECRET-P5-" not in str(err.value) + caplog.text
            assert canary not in str(err.value) + caplog.text

        asyncio.run(_run())
    finally:
        db.close()


@pytest.mark.parametrize("caller", ["receive_receipt", "reseller_request_receipt_catch"])
@pytest.mark.parametrize(
    "case",
    [
        "ordinary_legacy_with_composite_sibling",
        "custom_product_collision_with_composite_catalog",
        "renewal_custom_collision_with_composite_catalog_and_testplan_and_bank",
        "renewal_test_collision_with_composite_custom_product",
        "renewal_bank_collision_with_composite_custom_config",
    ],
)
def test_telegram_receipt_handlers_legacy_and_collision_controls(
    tmp_path, caplog, caller, case
):
    db, oid = _seed_legacy_collision_order(tmp_path, case)
    try:

        async def _run():
            handler, msg, state, bot, log = await _invoke_tg_receipt(db, caller, oid)
            await handler(msg, state, bot)
            order = db.get_order(oid)
            assert order["receipt_file_id"] == "synthetic-photo-id"
            assert order["receipt_type"] == "photo"
            assert order["admin_chat_id"] == OWNER and order["admin_message_id"] is not None
            admin_photos = [e for e in log.events if e.kind == "send_photo" and e.chat_id == OWNER]
            assert len(admin_photos) == 1
            assert f"#{oid}" in (admin_photos[0].text or "")
            assert any("رسید شما برای بررسی ارسال شد" in (e.text or "") for e in log.events)
            if caller == "receive_receipt":
                assert await state.get_state() is None and await state.get_data() == {}
            assert "SECRET-P5-" not in (admin_photos[0].text or "") + caplog.text

        asyncio.run(_run())
    finally:
        db.close()


@pytest.mark.parametrize(
    "control",
    [
        "premigration_both_handlers",
        "fallback_older_composite_order_does_not_block_newer_legacy_order",
        "fallback_unrelated_topup_preserved_with_ineligible_and_foreign_composite_orders",
        "foreign_renewal_target_owned_check_both_handlers",
    ],
)
def test_telegram_receipt_handlers_premigration_older_and_topup_controls(tmp_path, control):
    if control == "premigration_both_handlers":
        db = _open_main_db(tmp_path, migrated=False)
        try:
            sid, cat = _seed_panel_and_cat(db)
            leg_pid = db.add_product(cat, "Premig Ordinary", 100_000)
            leg_cpid = db.create_custom_config_product("Premig CCP", sid, flat_price_per_gb=10_000)
            leg_tpid = db.create_test_config_plan("Premig Test", "pt", sid, 100, 2)
            cfg_id = _assign_bank_config(db, USER, leg_pid, "https://sub.example.invalid/premig-bank")
            cc_custom = db.add_custom_config(
                USER, sid, "premig_cc", 10, 30, "https://sub.example.invalid/premig-cc",
                source="custom_config", product_id=leg_cpid,
            )
            cc_test = db.add_custom_config(
                USER, sid, "premig_test", 1, 1, "https://sub.example.invalid/premig-test",
                source="test", product_id=leg_tpid,
            )

            async def _run():
                for caller in ("receive_receipt", "reseller_request_receipt_catch"):
                    oids = [
                        db.create_order(USER, leg_pid, 100_000),
                        db.create_custom_config_order(USER, 10, f"pm_{caller}", sid, 100_000, custom_product_id=leg_cpid),
                        db.create_renewal_order(USER, "custom", cc_custom, "time", 0, 30, 50_000),
                        db.create_renewal_order(USER, "custom", cc_test, "time", 0, 30, 50_000),
                        db.create_renewal_order(USER, "config", cfg_id, "time", 0, 30, 50_000),
                    ]
                    for idx, oid in enumerate(reversed(oids)):
                        fid = f"premig-{caller}-{idx}"
                        handler, msg, state, bot, log = await _invoke_tg_receipt(db, caller, oid, file_id=fid)
                        await handler(msg, state, bot)
                        order = db.get_order(oid)
                        assert order["receipt_file_id"] == fid
                        assert order["admin_chat_id"] == OWNER

            asyncio.run(_run())
        finally:
            db.close()
        return

    if control == "fallback_older_composite_order_does_not_block_newer_legacy_order":
        db = _open_main_db(tmp_path, migrated=True)
        try:
            _, cat = _seed_panel_and_cat(db)
            comp_pid = db.add_product(cat, "SECRET-P5-OLDER-COMP", 100_000)
            _mark_composite(db, "products", comp_pid)
            leg_pid = db.add_product(cat, "Legacy Newer", 100_000)
            older_comp_oid = db.create_order(USER, comp_pid, 100_000)
            newer_leg_oid = db.create_order(USER, leg_pid, 100_000)
            older_before = dict(db.get_order(older_comp_oid))

            async def _run():
                handler, msg, state, bot, log = await _invoke_tg_receipt(
                    db, "reseller_request_receipt_catch", None
                )
                await handler(msg, state, bot)
                assert db.get_order(newer_leg_oid)["receipt_file_id"] == "synthetic-photo-id"
                assert dict(db.get_order(older_comp_oid)) == older_before
                assert any("رسید شما برای بررسی ارسال شد" in (e.text or "") for e in log.events)

            asyncio.run(_run())
        finally:
            db.close()
        return

    if control == "foreign_renewal_target_owned_check_both_handlers":
        db = _open_main_db(tmp_path, migrated=True, add_ccp_service_kind=True)
        try:
            sid, cat = _seed_panel_and_cat(db)
            comp_pid = db.add_product(cat, "SECRET-P5-TG-FOR-BANK", 100_000)
            _mark_composite(db, "products", comp_pid)
            foreign_cfg = _assign_bank_config(
                db, OTHER_USER, comp_pid, "https://sub.example.invalid/SECRET-P5-TG-FOR-CFG"
            )
            comp_cpid = db.create_custom_config_product("SECRET-P5-TG-FOR-CCP", sid, flat_price_per_gb=10_000)
            _mark_composite(db, "custom_config_products", comp_cpid)
            foreign_cc = db.add_custom_config(
                OTHER_USER, sid, "tg_for_cc", 10, 30, "https://sub.example.invalid/SECRET-P5-TG-FOR-CC",
                source="custom_config", product_id=comp_cpid,
            )

            async def _run():
                for caller in ("receive_receipt", "reseller_request_receipt_catch"):
                    oids = [
                        db.create_renewal_order(USER, "custom", foreign_cc, "time", 0, 30, 50_000),
                        db.create_renewal_order(USER, "config", foreign_cfg, "time", 0, 30, 50_000),
                    ]
                    for idx, oid in enumerate(reversed(oids)):
                        fid = f"for-{caller}-{idx}"
                        handler, msg, state, bot, log = await _invoke_tg_receipt(db, caller, oid, file_id=fid)
                        await handler(msg, state, bot)
                        assert db.get_order(oid)["receipt_file_id"] == fid

            asyncio.run(_run())
        finally:
            db.close()
        return

    # fallback_unrelated_topup_preserved_with_ineligible_and_foreign_composite_orders
    db = _open_main_db(tmp_path, migrated=True)
    try:
        _, cat = _seed_panel_and_cat(db)
        comp_pid = db.add_product(cat, "SECRET-P5-INELIG-COMP", 100_000)
        _mark_composite(db, "products", comp_pid)
        approved_comp = db.create_order(USER, comp_pid, 100_000)
        db.approve_order_auto(approved_comp)
        receipted_comp = db.create_order(USER, comp_pid, 100_000)
        db.set_order_receipt(receipted_comp, "already-there", "photo")
        foreign_comp = db.create_order(OTHER_USER, comp_pid, 100_000)
        topup_id = db.create_topup(USER, 88_000)

        comp_before = {
            oid: dict(db.get_order(oid))
            for oid in (approved_comp, receipted_comp, foreign_comp)
        }

        async def _run():
            handler, msg, state, bot, log = await _invoke_tg_receipt(
                db, "reseller_request_receipt_catch", None
            )
            await handler(msg, state, bot)
            topup = db.get_topup(topup_id)
            assert topup["receipt_file_id"] == "synthetic-photo-id"
            assert topup["admin_chat_id"] == OWNER and topup["admin_message_id"] is not None
            for oid, expected in comp_before.items():
                assert dict(db.get_order(oid)) == expected
            assert any("شارژ کیف پول شما برای بررسی ارسال شد" in (e.text or "") for e in log.events)

        asyncio.run(_run())
    finally:
        db.close()


# ===========================================================================
# 3. config_delivery.py:133 deliver_config_to_user
# ===========================================================================


def _bind_delivery_fakes(monkeypatch):
    qr_calls: list[str] = []
    fetch_calls: list[str] = []

    def _build_photo(link: str):
        qr_calls.append(link)
        return object()

    async def _fetch(link: str):
        fetch_calls.append(link)
        return ["vless://individual-p5-synthetic"]

    monkeypatch.setattr(config_delivery, "_build_qr_photo", _build_photo)
    monkeypatch.setattr(config_delivery, "fetch_individual_links", _fetch)
    return qr_calls, fetch_calls


@pytest.mark.parametrize(
    "mode",
    [
        "ordinary_product",
        "custom_product",
        "renewal_custom_product",
        "renewal_custom_test_plan",
        "renewal_custom_row",
        "renewal_bank_product",
        "renewal_bank_row",
    ],
)
def test_deliver_config_to_user_typed_associations_composite_refused(
    tmp_path, monkeypatch, caplog, mode
):
    db, oid, canary = _seed_composite_order(tmp_path, mode)
    try:
        qr_calls, fetch_calls = _bind_delivery_fakes(monkeypatch)
        log = TelegramLog()
        before = dump(db)
        link = f"https://sub.example.invalid/SECRET-P5-DELIV-LINK-{mode}"
        with caplog.at_level("WARNING"):
            with pytest.raises(ValueError, match="(?i)composite") as err:
                asyncio.run(
                    config_delivery.deliver_config_to_user(
                        RecordingBot(log),
                        USER,
                        f"SECRET-P5-DELIV-NAME-{mode}",
                        link,
                        final_price=100_000,
                        order_id=oid,
                        db=db,
                    )
                )
        assert log.events == []
        assert qr_calls == [] and fetch_calls == []
        assert dump(db) == before
        assert "SECRET-P5-" not in str(err.value) + caplog.text
        assert canary not in str(err.value) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "case",
    [
        "custom_product_collision_with_composite_catalog",
        "renewal_custom_collision_with_composite_catalog_and_testplan_and_bank",
        "renewal_test_collision_with_composite_custom_product",
        "renewal_bank_collision_with_composite_custom_config",
        "renewal_missing_and_foreign_target_safe",
        "premigration_custom_and_renewals",
    ],
)
def test_deliver_config_to_user_typed_collision_missing_and_premigration_controls(
    tmp_path, monkeypatch, case
):
    qr_calls, fetch_calls = _bind_delivery_fakes(monkeypatch)

    if case == "premigration_custom_and_renewals":
        db = _open_main_db(tmp_path, migrated=False)
        try:
            sid, cat = _seed_panel_and_cat(db)
            leg_pid = db.add_product(cat, "Premig Bank", 100_000)
            leg_cpid = db.create_custom_config_product("Premig CCP", sid, flat_price_per_gb=10_000)
            leg_tpid = db.create_test_config_plan("Premig Test", "pt", sid, 100, 2)
            cfg_id = _assign_bank_config(db, USER, leg_pid, "https://sub.example.invalid/premig-bank")
            cc_custom = db.add_custom_config(
                USER, sid, "premig_cc", 10, 30, "https://sub.example.invalid/premig-cc",
                source="custom_config", product_id=leg_cpid,
            )
            cc_test = db.add_custom_config(
                USER, sid, "premig_test", 1, 1, "https://sub.example.invalid/premig-test",
                source="test", product_id=leg_tpid,
            )
            oids = [
                db.create_custom_config_order(USER, 10, "premig_u", sid, 100_000, custom_product_id=leg_cpid),
                db.create_renewal_order(USER, "custom", cc_custom, "time", 0, 30, 50_000),
                db.create_renewal_order(USER, "custom", cc_test, "time", 0, 30, 50_000),
                db.create_renewal_order(USER, "config", cfg_id, "time", 0, 30, 50_000),
            ]
            for oid in oids:
                log = TelegramLog()
                link = f"https://sub.example.invalid/premig-delivery-{oid}"
                assert (
                    asyncio.run(
                        config_delivery.deliver_config_to_user(
                            RecordingBot(log), USER, "Premig Plan", link, final_price=50_000, order_id=oid, db=db
                        )
                    )
                    is None
                )
                assert [e.kind for e in log.events] == [
                    "send_photo",
                    "send_message",
                    "send_message",
                    "send_message",
                ]
                assert link in log.events[1].text
                assert "vless://individual-p5-synthetic" in log.events[2].text
                assert "50,000" in log.events[3].text
        finally:
            db.close()
        return

    if case == "renewal_missing_and_foreign_target_safe":
        db = _open_main_db(tmp_path, migrated=True, add_ccp_service_kind=True)
        try:
            sid, cat = _seed_panel_and_cat(db)
            comp_pid = db.add_product(cat, "SECRET-P5-FOREIGN-BANK", 100_000)
            _mark_composite(db, "products", comp_pid)
            foreign_cfg = _assign_bank_config(
                db, OTHER_USER, comp_pid, "https://sub.example.invalid/SECRET-P5-FOREIGN-CFG"
            )
            comp_cpid = db.create_custom_config_product("SECRET-P5-FOREIGN-CCP", sid, flat_price_per_gb=10_000)
            _mark_composite(db, "custom_config_products", comp_cpid)
            foreign_cc = db.add_custom_config(
                OTHER_USER, sid, "foreign_cc", 10, 30, "https://sub.example.invalid/SECRET-P5-FOREIGN-CC",
                source="custom_config", product_id=comp_cpid,
            )
            oids = [
                db.create_renewal_order(USER, "custom", 9999, "time", 0, 30, 50_000),
                db.create_renewal_order(USER, "config", 9999, "time", 0, 30, 50_000),
                db.create_renewal_order(USER, "custom", foreign_cc, "time", 0, 30, 50_000),
                db.create_renewal_order(USER, "config", foreign_cfg, "time", 0, 30, 50_000),
            ]
            for oid in oids:
                log = TelegramLog()
                link = f"https://sub.example.invalid/safe-renewal-{oid}"
                assert (
                    asyncio.run(
                        config_delivery.deliver_config_to_user(
                            RecordingBot(log), USER, "Safe Plan", link, final_price=50_000, order_id=oid, db=db
                        )
                    )
                    is None
                )
                assert [e.kind for e in log.events] == [
                    "send_photo",
                    "send_message",
                    "send_message",
                    "send_message",
                ]
        finally:
            db.close()
        return

    db, oid = _seed_legacy_collision_order(tmp_path, case)
    try:
        log = TelegramLog()
        link = f"https://sub.example.invalid/legacy-delivery-{case}"
        assert (
            asyncio.run(
                config_delivery.deliver_config_to_user(
                    RecordingBot(log), USER, "Legacy Plan", link, final_price=100_000, order_id=oid, db=db
                )
            )
            is None
        )
        assert [e.kind for e in log.events] == [
            "send_photo",
            "send_message",
            "send_message",
            "send_message",
        ]
        assert all(e.chat_id == USER for e in log.events)
        assert link in log.events[1].text
        assert "vless://individual-p5-synthetic" in log.events[2].text
        assert "100,000" in log.events[3].text
        assert qr_calls == [link] and fetch_calls == [link]
    finally:
        db.close()
