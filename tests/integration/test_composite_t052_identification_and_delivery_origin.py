"""T052-P01 (sensitive): extended shared composite identification & config_delivery Finding 1/2 origin guards.

Verifies on real composite.migrations.migrate v1 and unmigrated SQLite schemas (zero DB row-reader
monkeypatching):
1. Shared read-only classification in ``composite/identification.py`` (both ``db`` and atomic ``conn`` modes):
   - ``order_is_composite`` across ordinary, custom, and renewal orders (custom/config/stock targets,
     polymorphic ``source='test'``, current-owner originating purchases including ``configs.order_id IS NULL``
     reverse ``orders.config_id``, foreign-target opacity, real ``transfer_custom_config`` ownership,
     cross-table ID collisions, cycle safety, and pre-migration schemas).
   - ``extract_reseller_supply_product_ids`` and ``reseller_request_is_composite`` across explicit
     request markers, ``fixed_product`` primary and compact/spaced multi-item ``[[RESSELLER_SUPPLY_ITEMS:``
     secondary products, ``volume_credit`` non-fixed controls, and pre-migration schemas.
   - ``payment_ref_is_composite`` and ``invoice_is_composite`` across ``order``, ``reseller_request``,
     and ``wallet_topup`` numeric collisions.
2. Finding 1 & 2 carry-forward for ``config_delivery.deliver_config_to_user``:
   - Refusal BEFORE QR generation, Telegram sends, ``fetch_individual_links``, or summary text when ONLY
     the owned renewal target's originating purchase identifies a composite (forward ``custom_configs.order_id``,
     forward ``configs.order_id``, and ``configs.order_id IS NULL`` reverse ``orders.config_id``; both
     order-marked and originating-order-product-marked).
   - Permitted controls for foreign-owner origins, transferred custom configs (former-owner vs current-owner),
     and pre-migration schemas, with secret non-disclosure.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests._harness.legacy_bot import RecordingBot, TelegramLog, use_synthetic_bot_settings

use_synthetic_bot_settings()

import config_delivery
import database
from composite import migrations
from tests.integration.test_composite_ai_catalog_legacy import dump
from tests.integration.test_composite_legacy_guards import as_row

OWNER = 9001
BUYER = 5101
OTHER = 5102


def _open_db(
    tmp_path: Path,
    *,
    migrated: bool,
    add_ccp_kind: bool = False,
    add_resreq_kind: bool = False,
) -> database.Database:
    db_path = tmp_path / "main.db"
    db = database.Database(str(db_path))
    db.init_db(OWNER)
    if migrated:
        db.close()
        pre = tmp_path / "pre_upgrade"
        pre.mkdir(exist_ok=True)
        migrations.migrate(
            migrations.AuthorizedPaths(
                main=db_path,
                tenants=(),
                fsm=(),
                pre_upgrade_dir=pre,
                base_dir=tmp_path,
            ),
            expected_release="001-composite-subscriptions-t052-p01",
        )
        db = database.Database(str(db_path))
        with db._get_conn() as conn:
            if add_ccp_kind:
                conn.execute(
                    "ALTER TABLE custom_config_products "
                    "ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
                )
            if add_resreq_kind:
                conn.execute(
                    "ALTER TABLE reseller_requests "
                    "ADD COLUMN service_kind TEXT NOT NULL DEFAULT 'legacy'"
                )
    db.add_or_update_user(BUYER, "buyer5101", "Buyer")
    db.add_or_update_user(OTHER, "other5102", "Other")
    return db


def _mark(db: database.Database, table: str, row_id: int) -> None:
    assert table in {
        "products",
        "orders",
        "custom_config_products",
        "test_config_plans",
        "reseller_requests",
    }
    with db._get_conn() as conn:
        cur = conn.execute(
            f"UPDATE {table} SET service_kind='composite' WHERE id=?",
            (row_id,),
        )
        assert cur.rowcount == 1


def _seed_catalog(db: database.Database) -> SimpleNamespace:
    sid = db.add_panel_server(
        "Synthetic P01", "3xui", "https://panel.example.invalid", "user", "SECRET-DELIV-ORIGIN-PASS"
    )
    cat = db.add_category("Catalog P01")
    prod_leg = db.add_product(cat, "Legacy Pool Plan", 100_000)
    prod_orig_comp = db.add_product(cat, "SECRET-DELIV-ORIGIN-PROD", 120_000)
    ccp_leg = db.create_custom_config_product("Legacy Custom Plan", sid, flat_price_per_gb=10_000)
    tplan_leg = db.create_test_config_plan("Legacy Test Plan", "lt", sid, 100, 2)
    return SimpleNamespace(
        sid=sid,
        cat=cat,
        prod_leg=prod_leg,
        prod_orig_comp=prod_orig_comp,
        ccp_leg=ccp_leg,
        tplan_leg=tplan_leg,
    )


def _seed_origin_renewal(
    db: database.Database,
    cat_ids: SimpleNamespace,
    *,
    target_kind: str,
    link_mode: str,
    marker_on: str,
    origin_owner: int,
    target_owner: int = BUYER,
    renewal_owner: int = BUYER,
    order_target_kind: str | None = None,
) -> tuple[int, int, int]:
    """Create a legacy target linked to an originating purchase and a legacy renewal order.

    Returns ``(renewal_order_id, target_id, origin_order_id)``.
    """
    orig_prod = cat_ids.prod_orig_comp if marker_on == "origin_product" else cat_ids.prod_leg
    orig_oid = db.create_order(origin_owner, orig_prod, 100_000)
    with db._get_conn() as conn:
        conn.execute("UPDATE orders SET status='approved' WHERE id=?", (orig_oid,))
    if marker_on == "origin_order":
        _mark(db, "orders", orig_oid)
    elif marker_on == "origin_product":
        _mark(db, "products", cat_ids.prod_orig_comp)

    if target_kind == "custom":
        assert link_mode == "forward"
        target_id = db.add_custom_config(
            target_owner,
            cat_ids.sid,
            "p01_cc_user",
            10,
            30,
            "https://sub.example.invalid/SECRET-DELIV-ORIGIN-CC",
            order_id=orig_oid,
            source="custom_config",
            product_id=cat_ids.ccp_leg,
            expires_at="2030-01-01T00:00:00",
        )
    else:
        db.add_configs(cat_ids.prod_leg, ["https://sub.example.invalid/SECRET-DELIV-ORIGIN-BANK"])
        with db._get_conn() as conn:
            target_id = conn.execute("SELECT id FROM configs ORDER BY id DESC LIMIT 1").fetchone()["id"]
            if link_mode == "forward":
                conn.execute(
                    "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=?, "
                    "expires_at='2030-01-01T00:00:00' WHERE id=?",
                    (target_owner, orig_oid, target_id),
                )
            elif link_mode == "reverse":
                conn.execute(
                    "UPDATE configs SET is_used=1, assigned_user_id=?, order_id=NULL, "
                    "expires_at='2030-01-01T00:00:00' WHERE id=?",
                    (target_owner, target_id),
                )
                conn.execute(
                    "UPDATE orders SET config_id=? WHERE id=?",
                    (target_id, orig_oid),
                )
            else:
                raise ValueError(link_mode)

    kind_for_order = order_target_kind or target_kind
    ren_oid = db.create_renewal_order(renewal_owner, kind_for_order, target_id, "time", 0, 30, 50_000)
    return ren_oid, target_id, orig_oid


def _bind_delivery_spies(monkeypatch):
    qr_calls: list[str] = []
    fetch_calls: list[str] = []

    def _build_photo(link: str):
        qr_calls.append(link)
        return object()

    async def _fetch(link: str):
        fetch_calls.append(link)
        return ["vless://p01-synthetic-individual"]

    monkeypatch.setattr(config_delivery, "_build_qr_photo", _build_photo)
    monkeypatch.setattr(config_delivery, "fetch_individual_links", _fetch)
    return qr_calls, fetch_calls


# ===========================================================================
# 1. Extended composite.identification contract (db & atomic conn modes)
# ===========================================================================


@pytest.mark.parametrize("via_conn", [False, True], ids=["db", "conn"])
@pytest.mark.parametrize(
    "target_kind,link_mode,marker_on,origin_owner,expected",
    [
        ("custom", "forward", "origin_order", BUYER, True),
        ("custom", "forward", "origin_product", BUYER, True),
        ("custom", "forward", "origin_order", OTHER, False),
        ("custom", "forward", "origin_product", OTHER, False),
        ("config", "forward", "origin_order", BUYER, True),
        ("config", "forward", "origin_product", BUYER, True),
        ("config", "forward", "origin_order", OTHER, False),
        ("config", "reverse", "origin_order", BUYER, True),
        ("config", "reverse", "origin_product", BUYER, True),
        ("config", "reverse", "origin_order", OTHER, False),
        ("config", "reverse", "origin_product", OTHER, False),
    ],
)
def test_order_is_composite_renewal_origin_and_conn(
    tmp_path, via_conn, target_kind, link_mode, marker_on, origin_owner, expected
):
    db = _open_db(tmp_path, migrated=True)
    try:
        ids = _seed_catalog(db)
        ren_oid, _, _ = _seed_origin_renewal(
            db,
            ids,
            target_kind=target_kind,
            link_mode=link_mode,
            marker_on=marker_on,
            origin_owner=origin_owner,
        )
        ident = importlib.import_module("composite.identification")
        before = dump(db)
        order = db.get_order(ren_oid)
        if via_conn:
            with db._get_conn() as conn:
                actual = ident.order_is_composite(None, order, conn=conn)
        else:
            actual = ident.order_is_composite(db, order)
        assert actual is expected
        assert dump(db) == before
    finally:
        db.close()


@pytest.mark.parametrize("via_conn", [False, True], ids=["db", "conn"])
@pytest.mark.parametrize("order_target_kind", ["config", "stock"])
def test_order_is_composite_stock_alias_and_unassigned_bank(tmp_path, via_conn, order_target_kind):
    db = _open_db(tmp_path, migrated=True)
    try:
        ids = _seed_catalog(db)
        _mark(db, "products", ids.prod_orig_comp)
        db.add_configs(ids.prod_orig_comp, ["https://sub.example.invalid/unassigned-comp"])
        with db._get_conn() as conn:
            cfg_id = conn.execute("SELECT id FROM configs ORDER BY id DESC LIMIT 1").fetchone()["id"]
        ren_oid = db.create_renewal_order(BUYER, order_target_kind, cfg_id, "time", 0, 30, 50_000)
        ident = importlib.import_module("composite.identification")
        order = db.get_order(ren_oid)
        before = dump(db)
        if via_conn:
            with db._get_conn() as conn:
                assert ident.order_is_composite(None, order, conn=conn) is True
        else:
            assert ident.order_is_composite(db, order) is True
        # Foreign-assigned composite bank target MUST stay opaque (False).
        with db._get_conn() as conn:
            conn.execute("UPDATE configs SET assigned_user_id=? WHERE id=?", (OTHER, cfg_id))
        if via_conn:
            with db._get_conn() as conn:
                assert ident.order_is_composite(None, order, conn=conn) is False
        else:
            assert ident.order_is_composite(db, order) is False
        assert db.get_config_by_id(cfg_id)["assigned_user_id"] == OTHER
    finally:
        db.close()


def test_order_is_composite_cycle_safe(tmp_path):
    db = _open_db(tmp_path, migrated=True)
    try:
        ids = _seed_catalog(db)
        db.add_configs(ids.prod_leg, ["https://sub.example.invalid/cycle-bank"])
        with db._get_conn() as conn:
            cfg_id = conn.execute("SELECT id FROM configs ORDER BY id DESC LIMIT 1").fetchone()["id"]
            conn.execute("UPDATE configs SET is_used=1, assigned_user_id=? WHERE id=?", (BUYER, cfg_id))
        ren_oid = db.create_renewal_order(BUYER, "config", cfg_id, "time", 0, 30, 50_000)
        with db._get_conn() as conn:
            conn.execute("UPDATE configs SET order_id=? WHERE id=?", (ren_oid, cfg_id))
            conn.execute("UPDATE orders SET config_id=? WHERE id=?", (cfg_id, ren_oid))
        ident = importlib.import_module("composite.identification")
        order = db.get_order(ren_oid)
        assert ident.order_is_composite(db, order) is False
        with db._get_conn() as conn:
            assert ident.order_is_composite(None, order, conn=conn) is False
    finally:
        db.close()


@pytest.mark.parametrize("via_conn", [False, True], ids=["db", "conn"])
@pytest.mark.parametrize(
    "mode,expected",
    [
        ("primary_composite", True),
        ("compact_secondary_composite", True),
        ("spaced_secondary_composite", True),
        ("request_row_composite_fixed_model", True),
        ("request_row_composite_volume_model", False),
        ("multi_all_legacy_with_unrelated_composite", False),
        ("nonfixed_volume_with_composite_primary_and_secondary", False),
        ("premigration_compact_multiitem", False),
    ],
)
def test_reseller_request_and_invoice_identification(tmp_path, via_conn, mode, expected):
    migrated = mode != "premigration_compact_multiitem"
    add_resreq = mode in {
        "request_row_composite_fixed_model",
        "request_row_composite_volume_model",
    }
    db = _open_db(tmp_path, migrated=migrated, add_resreq_kind=add_resreq)
    try:
        cat = db.add_category("Supply")
        p_leg = db.add_product(cat, "Primary Legacy", 1000)
        p_sec = db.add_product(cat, "Secondary Product", 1000)
        p_unrel = db.add_product(cat, "Unrelated Product", 1000)
        if migrated:
            if mode == "primary_composite":
                _mark(db, "products", p_leg)
            elif mode in {
                "compact_secondary_composite",
                "spaced_secondary_composite",
                "nonfixed_volume_with_composite_primary_and_secondary",
            }:
                _mark(db, "products", p_sec)
            elif mode == "multi_all_legacy_with_unrelated_composite":
                _mark(db, "products", p_unrel)

        items = [{"product_id": p_leg, "quantity": 2}, {"product_id": p_sec, "quantity": 4}]
        if mode == "spaced_secondary_composite":
            text = f"Note [[RESSELLER_SUPPLY_ITEMS: {json.dumps(items)} ]]"
        else:
            text = f"Note [[RESSELLER_SUPPLY_ITEMS:{json.dumps(items, separators=(',', ':'))}]]"

        supply_model = (
            "volume_credit"
            if mode in {
                "request_row_composite_volume_model",
                "nonfixed_volume_with_composite_primary_and_secondary",
            }
            else "fixed_product"
        )
        supply_pid = (
            p_sec if mode == "nonfixed_volume_with_composite_primary_and_secondary" else p_leg
        )
        rid = db.create_reseller_request(
            BUYER,
            10 if supply_model == "volume_credit" else 0,
            text,
            supply_model=supply_model,
            supply_product_id=supply_pid,
            supply_qty=2,
            bot_choice="none",
        )
        if mode in {
            "request_row_composite_fixed_model",
            "request_row_composite_volume_model",
        }:
            _mark(db, "reseller_requests", rid)

        # Create colliding composite order with identical numeric id == rid to test domain isolation.
        oid = db.create_order(BUYER, p_leg, 1000)
        assert oid == rid
        if migrated:
            _mark(db, "orders", oid)

        ident = importlib.import_module("composite.identification")
        req = db.get_reseller_request(rid)
        before = dump(db)

        if supply_model == "fixed_product":
            assert ident.extract_reseller_supply_product_ids(req) == [p_leg, p_sec]
        else:
            assert ident.extract_reseller_supply_product_ids(req) == []

        if via_conn:
            with db._get_conn() as conn:
                assert ident.reseller_request_is_composite(None, req, conn=conn) is expected
                assert ident.payment_ref_is_composite(None, "reseller_request", rid, conn=conn) is expected
                assert ident.payment_ref_is_composite(None, "wallet_topup", rid, conn=conn) is False
                assert ident.invoice_is_composite(None, {"kind": "reseller_request", "ref_id": rid}, conn=conn) is expected
                assert ident.invoice_is_composite(None, {"kind": "wallet_topup", "ref_id": rid}, conn=conn) is False
                assert ident.invoice_is_composite(None, {"kind": "order", "ref_id": oid}, conn=conn) is migrated
        else:
            assert ident.reseller_request_is_composite(db, req) is expected
            assert ident.payment_ref_is_composite(db, "reseller_request", rid) is expected
            assert ident.payment_ref_is_composite(db, "wallet_topup", rid) is False
            assert ident.invoice_is_composite(db, as_row({"kind": "reseller_request", "ref_id": rid}, "sqlite")) is expected
            assert ident.invoice_is_composite(db, as_row({"kind": "wallet_topup", "ref_id": rid}, "dict")) is False
            assert ident.invoice_is_composite(db, {"kind": "order", "ref_id": oid}) is migrated
        assert dump(db) == before
    finally:
        db.close()


# ===========================================================================
# 2. Finding 1 & 2 carry-forward: config_delivery.deliver_config_to_user
# ===========================================================================


@pytest.mark.parametrize(
    "target_kind,link_mode,marker_on",
    [
        ("custom", "forward", "origin_order"),
        ("custom", "forward", "origin_product"),
        ("config", "forward", "origin_order"),
        ("config", "forward", "origin_product"),
        ("config", "reverse", "origin_order"),
        ("config", "reverse", "origin_product"),
    ],
)
def test_deliver_config_refuses_owned_composite_origin_before_publication(
    tmp_path, monkeypatch, caplog, target_kind, link_mode, marker_on
):
    db = _open_db(tmp_path, migrated=True)
    try:
        ids = _seed_catalog(db)
        ren_oid, _, _ = _seed_origin_renewal(
            db,
            ids,
            target_kind=target_kind,
            link_mode=link_mode,
            marker_on=marker_on,
            origin_owner=BUYER,
        )
        qr_calls, fetch_calls = _bind_delivery_spies(monkeypatch)
        log = TelegramLog()
        before = dump(db)
        link = f"https://sub.example.invalid/SECRET-DELIV-ORIGIN-{target_kind}-{link_mode}"
        with caplog.at_level(logging.WARNING):
            with pytest.raises(ValueError, match="(?i)composite") as exc_info:
                asyncio.run(
                    config_delivery.deliver_config_to_user(
                        RecordingBot(log),
                        BUYER,
                        "SECRET-DELIV-ORIGIN-NAME",
                        link,
                        final_price=50_000,
                        order_id=ren_oid,
                        db=db,
                    )
                )
        assert log.events == [], "deliver_config_to_user emitted Telegram messages before origin refusal"
        assert qr_calls == [] and fetch_calls == [], "deliver_config_to_user generated QR or fetched links before refusal"
        assert dump(db) == before
        assert "SECRET-DELIV-ORIGIN" not in str(exc_info.value) + caplog.text
    finally:
        db.close()


@pytest.mark.parametrize(
    "control",
    [
        "foreign_origin_custom_forward",
        "foreign_origin_config_forward",
        "foreign_origin_config_reverse",
        "transferred_former_owner_origin_allowed",
        "transferred_current_owner_origin_refused",
        "premigration_origin_renewal_allowed",
    ],
)
def test_deliver_config_origin_controls_and_transfer_ownership(
    tmp_path, monkeypatch, caplog, control
):
    migrated = control != "premigration_origin_renewal_allowed"
    db = _open_db(tmp_path, migrated=migrated)
    try:
        ids = _seed_catalog(db)
        qr_calls, fetch_calls = _bind_delivery_spies(monkeypatch)
        log = TelegramLog()

        if control == "foreign_origin_custom_forward":
            ren_oid, _, _ = _seed_origin_renewal(
                db, ids, target_kind="custom", link_mode="forward", marker_on="origin_order", origin_owner=OTHER
            )
            should_refuse = False
            recipient = BUYER
        elif control == "foreign_origin_config_forward":
            ren_oid, _, _ = _seed_origin_renewal(
                db, ids, target_kind="config", link_mode="forward", marker_on="origin_product", origin_owner=OTHER
            )
            should_refuse = False
            recipient = BUYER
        elif control == "foreign_origin_config_reverse":
            ren_oid, _, _ = _seed_origin_renewal(
                db, ids, target_kind="config", link_mode="reverse", marker_on="origin_order", origin_owner=OTHER
            )
            should_refuse = False
            recipient = BUYER
        elif control == "transferred_former_owner_origin_allowed":
            _, cc_id, _ = _seed_origin_renewal(
                db, ids, target_kind="custom", link_mode="forward", marker_on="origin_order", origin_owner=BUYER
            )
            assert db.transfer_custom_config(cc_id, BUYER, OTHER)
            ren_oid = db.create_renewal_order(OTHER, "custom", cc_id, "time", 0, 30, 50_000)
            should_refuse = False
            recipient = OTHER
        elif control == "transferred_current_owner_origin_refused":
            _, cc_id, _ = _seed_origin_renewal(
                db, ids, target_kind="custom", link_mode="forward", marker_on="none", origin_owner=BUYER
            )
            assert db.transfer_custom_config(cc_id, BUYER, OTHER)
            cur_orig = db.create_order(OTHER, ids.prod_leg, 100_000)
            _mark(db, "orders", cur_orig)
            with db._get_conn() as conn:
                conn.execute("UPDATE custom_configs SET order_id=? WHERE id=?", (cur_orig, cc_id))
            ren_oid = db.create_renewal_order(OTHER, "custom", cc_id, "time", 0, 30, 50_000)
            should_refuse = True
            recipient = OTHER
        else:
            ren_oid, _, _ = _seed_origin_renewal(
                db, ids, target_kind="config", link_mode="reverse", marker_on="none", origin_owner=BUYER
            )
            should_refuse = False
            recipient = BUYER

        link = f"https://sub.example.invalid/SECRET-DELIV-ORIGIN-{control}"
        before = dump(db)
        with caplog.at_level(logging.WARNING):
            if should_refuse:
                with pytest.raises(ValueError, match="(?i)composite") as exc_info:
                    asyncio.run(
                        config_delivery.deliver_config_to_user(
                            RecordingBot(log),
                            recipient,
                            "SECRET-DELIV-ORIGIN-NAME",
                            link,
                            final_price=50_000,
                            order_id=ren_oid,
                            db=db,
                        )
                    )
                assert log.events == [] and qr_calls == [] and fetch_calls == []
                assert dump(db) == before
                assert "SECRET-DELIV-ORIGIN" not in str(exc_info.value) + caplog.text
            else:
                assert (
                    asyncio.run(
                        config_delivery.deliver_config_to_user(
                            RecordingBot(log),
                            recipient,
                            "Legacy Plan",
                            link,
                            final_price=50_000,
                            order_id=ren_oid,
                            db=db,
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
                assert all(e.chat_id == recipient for e in log.events)
                assert link in log.events[1].text
                assert "vless://p01-synthetic-individual" in log.events[2].text
                assert "50,000" in log.events[3].text
                assert qr_calls == [link] and fetch_calls == [link]
    finally:
        db.close()
