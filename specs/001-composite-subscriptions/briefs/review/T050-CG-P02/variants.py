"""T050-CG-P02 scratch-only executable reference and independent rule mutations.

Patches database.py:6055 (expire_stale_card_to_card_invoices) in scratch using
single-connection classification and tests both direct SQL and all 4 callers
(handlers_user.cb_check_card_auto, miniapp.api_card_auto_invoice_status,
card_to_card_payment.match_and_complete, miniapp.api_sms_forwarder_webhook).
"""
import ast

SOURCES = ["database.py", "handlers_user.py", "miniapp/server.py", "card_to_card_payment.py"]
EXPECT = {}
TEST_FILE = "tests/integration/test_composite_card_expiry_sql_guards.py"

HELPER = '''
def _p2_is_composite(row):
    return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"


def _p2_blocked_card_invoice(conn, invoice):
    if _p2_is_composite(invoice):
        return True
    kind = invoice["kind"]
    ref_id = invoice["ref_id"]
    uid = invoice["user_id"]
    if kind == "order":
        order = conn.execute("SELECT * FROM orders WHERE id=?", (ref_id,)).fetchone()
        if order is None or order["user_id"] != uid:
            return False
        if _p2_is_composite(order):
            return True
        if order["is_renewal"] and order["renewal_target_kind"] == "custom":
            target = conn.execute(
                "SELECT * FROM custom_configs WHERE id=? AND user_id=?",
                (order["renewal_target_id"], uid),
            ).fetchone()
            if target is not None:
                if _p2_is_composite(target):
                    return True
                if target["order_id"] is not None:
                    orig = conn.execute("SELECT * FROM orders WHERE id=?", (target["order_id"],)).fetchone()
                    if _p2_is_composite(orig):
                        return True
                    if orig is not None and orig["product_id"]:
                        op = conn.execute("SELECT * FROM products WHERE id=?", (orig["product_id"],)).fetchone()
                        if _p2_is_composite(op):
                            return True
                if target["product_id"] is not None:
                    src = target["source"] if "source" in target.keys() else "custom_config"
                    tbl = "test_config_plans" if src == "test" else "custom_config_products"
                    tp = conn.execute(f"SELECT * FROM {tbl} WHERE id=?", (target["product_id"],)).fetchone()
                    if _p2_is_composite(tp):
                        return True
        elif order["is_renewal"] and order["renewal_target_kind"] == "config":
            target = conn.execute("SELECT * FROM configs WHERE id=?", (order["renewal_target_id"],)).fetchone()
            if target is not None and target["assigned_user_id"] == uid:
                if _p2_is_composite(target):
                    return True
                if target["product_id"]:
                    pp = conn.execute("SELECT * FROM products WHERE id=?", (target["product_id"],)).fetchone()
                    if _p2_is_composite(pp):
                        return True
                if "order_id" in target.keys() and target["order_id"] is not None:
                    orig = conn.execute("SELECT * FROM orders WHERE id=?", (target["order_id"],)).fetchone()
                    if _p2_is_composite(orig):
                        return True
        elif order["is_custom_config"]:
            if "custom_product_id" in order.keys() and order["custom_product_id"] is not None:
                cp = conn.execute(
                    "SELECT * FROM custom_config_products WHERE id=?",
                    (order["custom_product_id"],),
                ).fetchone()
                if _p2_is_composite(cp):
                    return True
        elif order["product_id"]:
            prod = conn.execute("SELECT * FROM products WHERE id=?", (order["product_id"],)).fetchone()
            if _p2_is_composite(prod):
                return True
    elif kind == "reseller_request":
        req = conn.execute("SELECT * FROM reseller_requests WHERE id=?", (ref_id,)).fetchone()
        if req is not None and req["user_id"] == uid and req["supply_model"] == "fixed_product":
            if _p2_is_composite(req):
                return True
            if req["supply_product_id"] is not None:
                sp = conn.execute("SELECT * FROM products WHERE id=?", (req["supply_product_id"],)).fetchone()
                if _p2_is_composite(sp):
                    return True
    return False

'''

EXPIRE_REF = '''    def expire_stale_card_to_card_invoices(self):
        """فاکتورهای در انتظاری که مهلت‌شان گذشته را به 'manual_review' می‌برد."""
        now = datetime.utcnow().isoformat()
        with self._get_conn() as conn:
            candidates = conn.execute(
                "SELECT * FROM card_to_card_invoices WHERE status='pending' AND expires_at < ?",
                (now,),
            ).fetchall()
            protected = [row["id"] for row in candidates if _p2_blocked_card_invoice(conn, row)]
            if protected:
                import logging
                logging.getLogger(__name__).warning("composite_unsupported")
            slots = ",".join("?" for _ in protected) or "0"
            conn.execute(
                "UPDATE card_to_card_invoices SET status='manual_review', updated_at=? "
                "WHERE status='pending' AND expires_at < ? AND (id NOT IN (" + slots + "))",
                (now, now, *protected),
            )
'''


def once(text, before, after):
    assert text.count(before) == 1, (before, text.count(before))
    return text.replace(before, after)


def replace_count(text, before, after, count):
    assert text.count(before) == count, (before, text.count(before), count)
    return text.replace(before, after)


def change_func(source, name, fn):
    tree = ast.parse(source)
    matches = [
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name
    ]
    assert len(matches) == 1, (name, len(matches))
    node = matches[0]
    lines = source.splitlines(keepends=True)
    return "".join(lines[: node.lineno - 1]) + fn("".join(lines[node.lineno - 1 : node.end_lineno])) + "".join(lines[node.end_lineno :])


def variants(db_src, hu_src, ma_src, c2c_src):
    EXPECT.clear()
    db_ref = HELPER + change_func(db_src, "expire_stale_card_to_card_invoices", lambda _s: EXPIRE_REF)
    ast.parse(db_ref)
    ref_tuple = (db_ref, hu_src, ma_src, c2c_src)
    yield "reference", *ref_tuple

    def emit(name, db_s, hu_s, ma_s, c2c_s, targets):
        assert (db_s, hu_s, ma_s, c2c_s) != ref_tuple, name
        for src in (db_s, hu_s, ma_s, c2c_s):
            ast.parse(src)
        EXPECT[name] = targets
        return name, db_s, hu_s, ma_s, c2c_s

    def emit_db(name, fn_name, transform, targets):
        return emit(name, change_func(db_ref, fn_name, transform), hu_src, ma_src, c2c_src, targets)

    # 1. Core exclusion & ordering mutations (tested across direct SQL + all 4 callers)
    yield emit_db(
        "omit_exclusion",
        "expire_stale_card_to_card_invoices",
        lambda s: once(s, "AND (id NOT IN (", "AND (1 OR id NOT IN ("),
        [
            (f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_marked]", "preserve stale composite bytes"),
            (f"{TEST_FILE}::test_cb_check_card_auto_legacy_preserves_other_owners_stale_composite[tg_check_legacy_stale]", "cb_check_card_auto"),
            (f"{TEST_FILE}::test_api_card_auto_invoice_status_legacy_preserves_other_owners_stale_composite[miniapp_status_legacy_stale]", "api_card_auto_invoice_status"),
            (f"{TEST_FILE}::test_match_and_complete_preserves_other_owners_stale_composite[direct_match_unmatched]", "match_and_complete"),
            (f"{TEST_FILE}::test_api_sms_forwarder_webhook_preserves_other_owners_stale_composite[webhook_sms_matched_legacy]", "api_sms_forwarder_webhook"),
            (f"{TEST_FILE}::test_api_sms_forwarder_webhook_preserves_other_owners_stale_composite[webhook_sms_unmatched]", "api_sms_forwarder_webhook"),
        ],
    )
    yield emit_db(
        "invert_exclusion",
        "expire_stale_card_to_card_invoices",
        lambda s: once(s, "AND (id NOT IN (", "AND (id IN ("),
        [
            (f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_marked]", "preserve stale composite bytes"),
            (f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[legacy_order_past]", "preserve stale composite bytes"),
        ],
    )
    yield emit_db(
        "late_update_before_filter",
        "expire_stale_card_to_card_invoices",
        lambda s: once(
            s,
            "            protected = [row[\"id\"] for row in candidates if _p2_blocked_card_invoice(conn, row)]",
            "            conn.execute(\"UPDATE card_to_card_invoices SET status='manual_review', updated_at=? WHERE status='pending' AND expires_at < ?\", (now, now))\n"
            "            protected = [row[\"id\"] for row in candidates if _p2_blocked_card_invoice(conn, row)]",
        ),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_marked]", "preserve stale composite bytes")],
    )

    # 2. Warning, reason, secret redaction & false-warning mutations
    yield emit_db(
        "no_warning",
        "expire_stale_card_to_card_invoices",
        lambda s: once(s, '                logging.getLogger(__name__).warning("composite_unsupported")\n', "                pass\n"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_marked]", "explicit sanitized composite warning")],
    )
    yield emit_db(
        "wrong_warning_reason",
        "expire_stale_card_to_card_invoices",
        lambda s: once(s, '"composite_unsupported"', '"unavailable"'),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_marked]", "explicit sanitized composite warning")],
    )
    yield emit_db(
        "leak_card_secret",
        "expire_stale_card_to_card_invoices",
        lambda s: once(
            s,
            'logging.getLogger(__name__).warning("composite_unsupported")',
            'logging.getLogger(__name__).warning("composite_unsupported %s", conn.execute("SELECT card_number FROM card_to_card_cards LIMIT 1").fetchone()[0])',
        ),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_marked]", "SECRET-CARD")],
    )
    yield emit_db(
        "false_warning_on_ineligible",
        "expire_stale_card_to_card_invoices",
        lambda s: once(s, "if protected:", "if True:"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[protected_equal_not_eligible]", "must not emit composite skip warning")],
    )

    # 3. Over-strict & pre-migration compatibility mutations
    yield emit_db(
        "overstrict_all_pending",
        "expire_stale_card_to_card_invoices",
        lambda s: once(s, "if _p2_blocked_card_invoice(conn, row)", "if True"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[legacy_order_past]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "overstrict_premigration",
        "_p2_blocked_card_invoice",
        lambda s: once(s, "if _p2_is_composite(order):", 'if "service_kind" not in order.keys() or _p2_is_composite(order):'),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[pre_migration_schema_past]", "preserve stale composite bytes")],
    )

    # 4. Individual typed association mutations
    yield emit_db(
        "omit_order_self",
        "_p2_blocked_card_invoice",
        lambda s: once(s, "if _p2_is_composite(order):", "if False:"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_marked]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "omit_order_product",
        "_p2_blocked_card_invoice",
        lambda s: once(s, "if _p2_is_composite(prod):", "if False:"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_product_marked]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "omit_custom_purchase_product",
        "_p2_blocked_card_invoice",
        lambda s: once(s, "if _p2_is_composite(cp):", "if False:"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[custom_purchase_product_marked]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "omit_pool_renewal_product",
        "_p2_blocked_card_invoice",
        lambda s: once(s, "if _p2_is_composite(pp):", "if False:"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[pool_renewal_product_marked]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "omit_custom_renewal_origin_order",
        "_p2_blocked_card_invoice",
        lambda s: once(s, 'if target["order_id"] is not None:', "if False:"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[custom_renewal_origin_order_marked]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "omit_fixed_request_product",
        "_p2_blocked_card_invoice",
        lambda s: once(s, "if _p2_is_composite(sp):", "if False:"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[fixed_request_product_marked]", "preserve stale composite bytes")],
    )

    # 5. Namespace & kind collision mutations
    yield emit_db(
        "wallet_kind_collision",
        "_p2_blocked_card_invoice",
        lambda s: once(s, 'if kind == "order":', 'if kind in ("order", "wallet_topup"):'),
        [
            (f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[wallet_topup_collision_past]", "preserve stale composite bytes"),
            (f"{TEST_FILE}::test_cb_check_card_auto_legacy_preserves_other_owners_stale_composite[tg_check_wallet_collision]", "cb_check_card_auto"),
        ],
    )
    yield emit_db(
        "nonfixed_request_overstrict",
        "_p2_blocked_card_invoice",
        lambda s: once(s, ' and req["supply_model"] == "fixed_product"', ""),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[nonfixed_request_collision_past]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "request_order_namespace_collision",
        "_p2_blocked_card_invoice",
        lambda s: once(
            s,
            'elif kind == "reseller_request":',
            'elif kind == "reseller_request":\n        if _p2_is_composite(conn.execute("SELECT * FROM orders WHERE id=?", (ref_id,)).fetchone()): return True',
        ),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[fixed_legacy_order_collision_past]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "wrong_ref_uses_invoice_id",
        "_p2_blocked_card_invoice",
        lambda s: once(s, 'ref_id = invoice["ref_id"]', 'ref_id = invoice["id"]'),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[order_marked]", "preserve stale composite bytes")],
    )

    # 6. SQL status, timestamp & strict cutoff boundary mutations
    yield emit_db(
        "wrong_status_target",
        "expire_stale_card_to_card_invoices",
        lambda s: once(s, "SET status='manual_review'", "SET status='expired'"),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[legacy_order_past]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "wrong_updated_at",
        "expire_stale_card_to_card_invoices",
        lambda s: once(s, "(now, now, *protected)", '("2000-01-01T00:00:00", now, *protected)'),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[legacy_order_past]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "equal_cutoff_le",
        "expire_stale_card_to_card_invoices",
        lambda s: replace_count(s, "expires_at < ?", "expires_at <= ?", 2),
        [
            (f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[legacy_order_equal]", "preserve stale composite bytes"),
            (f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[protected_equal_not_eligible]", "must not emit composite skip warning"),
        ],
    )
    yield emit_db(
        "include_completed_status",
        "expire_stale_card_to_card_invoices",
        lambda s: replace_count(s, "status='pending'", "status IN ('pending','completed')", 2),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[legacy_completed_past]", "preserve stale composite bytes")],
    )
    yield emit_db(
        "include_manual_review_status",
        "expire_stale_card_to_card_invoices",
        lambda s: replace_count(s, "status='pending'", "status IN ('pending','manual_review')", 2),
        [(f"{TEST_FILE}::test_expire_stale_card_to_card_invoices_direct_sql[legacy_manual_review_past]", "preserve stale composite bytes")],
    )

    # 7. Caller-side boundary mutations (proving each caller truly drives global expiry & exact legacy outcome)
    yield emit(
        "caller_tg_bypass_expiry",
        db_ref,
        change_func(hu_src, "cb_check_card_auto", lambda s: once(s, "await asyncio.to_thread(db.expire_stale_card_to_card_invoices)", "pass")),
        ma_src,
        c2c_src,
        [(f"{TEST_FILE}::test_cb_check_card_auto_legacy_preserves_other_owners_stale_composite[tg_check_legacy_stale]", "cb_check_card_auto")],
    )
    yield emit(
        "caller_miniapp_status_bypass_expiry",
        db_ref,
        hu_src,
        change_func(ma_src, "api_card_auto_invoice_status", lambda s: once(s, "db.expire_stale_card_to_card_invoices()", "pass")),
        c2c_src,
        [(f"{TEST_FILE}::test_api_card_auto_invoice_status_legacy_preserves_other_owners_stale_composite[miniapp_status_legacy_stale]", "manual_review")],
    )
    yield emit(
        "caller_match_bypass_expiry",
        db_ref,
        hu_src,
        ma_src,
        change_func(c2c_src, "match_and_complete", lambda s: once(s, "db.expire_stale_card_to_card_invoices()", "pass")),
        [
            (f"{TEST_FILE}::test_match_and_complete_preserves_other_owners_stale_composite[direct_match_legacy]", "match_and_complete"),
            (f"{TEST_FILE}::test_match_and_complete_preserves_other_owners_stale_composite[direct_match_unmatched]", "match_and_complete"),
            (f"{TEST_FILE}::test_api_sms_forwarder_webhook_preserves_other_owners_stale_composite[webhook_sms_unmatched]", "api_sms_forwarder_webhook"),
        ],
    )
    yield emit(
        "caller_webhook_unmatched_status",
        db_ref,
        hu_src,
        change_func(
            ma_src,
            "api_sms_forwarder_webhook",
            lambda s: once(s, 'status="no_match",\n                              raw_body=json.dumps(body, ensure_ascii=False))\n        return {"status": "ignored"}', 'status="no_match",\n                              raw_body=json.dumps(body, ensure_ascii=False))\n        return {"status": "ok"}'),
        ),
        c2c_src,
        [(f"{TEST_FILE}::test_api_sms_forwarder_webhook_preserves_other_owners_stale_composite[webhook_sms_unmatched]", "ignored")],
    )
