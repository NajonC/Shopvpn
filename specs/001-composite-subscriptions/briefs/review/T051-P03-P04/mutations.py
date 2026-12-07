"""Real T051 worker guard mutations, adapted from T050b/CG-P01 plans.

Missing safeguards, first-effect ordering, owner/product traversal, and permitted
legacy inputs are mutated independently; tests and shared checkout stay intact.
"""
import ast

REMINDERS = "renewal_reminders.py"
CONNECT = "connect_alerts.py"
STOCK = "stock_alerts.py"
IDENTITY = "composite/identification.py"
SOURCES = [REMINDERS, CONNECT, STOCK, IDENTITY]
NEW = "tests/integration/test_composite_native_transfer_workers.py"
NATIVE = "tests/integration/test_composite_t051_reminder_connect_native_sql.py"
AUTO = "tests/integration/test_composite_t051_auto_renewal_native_sql.py"
STOCK_TEST = "tests/integration/test_composite_stock_alert_direct_sql.py"
REM_TEST = "tests/integration/test_composite_reminder_guards.py"


def once(source, before, after):
    assert source.count(before) == 1, (before, source.count(before))
    return source.replace(before, after)


def in_function(source, name, edit):
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(nodes) == 1, name
    n = nodes[0]
    lines = source.splitlines(keepends=True)
    return "".join(lines[:n.lineno - 1]) + edit("".join(lines[n.lineno - 1:n.end_lineno])) + "".join(lines[n.end_lineno:])


def variants(sources):
    rr, ca, sa, ident = (sources[p] for p in SOURCES)
    reminder_guard = '''    if await _db(service_is_composite, db, kind, _row_id(row, "config_id"), row=row):
        logger.warning("Skipping composite service in legacy {marker} reminder job.")
        return False
'''
    for function, marker, mark_attr in [
        ("_send_single_reminder", "renewal", "mark_renewal_reminder_sent"),
        ("_send_single_volume_reminder", "volume", "mark_volume_reminder_sent"),
    ]:
        guard = reminder_guard.format(marker=marker)
        targets = [f"{NATIVE}::test_native_direct_helper_narrow_row_refused", f"{NEW}::test_native_unassigned_bank_origin"]
        yield marker + "_guard_missing", REMINDERS, in_function(rr, function, lambda s: once(s, guard, "")), targets
        yield marker + "_guard_overstrict", REMINDERS, in_function(rr, function, lambda s: once(s, 'if await _db(service_is_composite, db, kind, _row_id(row, "config_id"), row=row):', 'if True:')), [f"{NEW}::test_transfer_native_notification", f"{NEW}::test_native_unassigned_bank_origin"]
        late = in_function(rr, function, lambda s: once(once(s, guard, ""), '    info = await fetch_sub_info(row["link"])\n', '    info = await fetch_sub_info(row["link"])\n' + guard))
        yield marker + "_guard_after_fetch", REMINDERS, late, targets
        late_mark = in_function(rr, function, lambda s: once(once(s, guard, ""), '        await _db(mark_fn, row["config_id"])\n', '        await _db(mark_fn, row["config_id"])\n' + "".join("    " + line + "\n" for line in guard.splitlines())) )
        yield marker + "_guard_after_noowner_mark", REMINDERS, late_mark, [f"{NEW}::test_native_unassigned_bank_origin"]
        wrong_kind = in_function(rr, function, lambda s: once(s, 'db, kind, _row_id(row, "config_id")', 'db, "custom" if kind == "config" else "config", _row_id(row, "config_id")'))
        yield marker + "_wrong_source", REMINDERS, wrong_kind, [f"{NATIVE}::test_native_direct_helper_narrow_row_refused"]

    auto_guard = '''        if await _db(service_is_composite, db, "custom", _row_id(row, "id"), row=row):
            logger.warning("Skipping composite service in legacy auto-renewal job.")
            continue
'''
    yield "auto_guard_missing", REMINDERS, once(rr, auto_guard, ""), [f"{AUTO}::test_auto_renewal_native_parent_composite_refused"]
    yield "auto_guard_overstrict", REMINDERS, once(rr, 'if await _db(service_is_composite, db, "custom", _row_id(row, "id"), row=row):', 'if True:'), [f"{NEW}::test_transfer_native_auto_renewal"]
    late_auto = once(rr, auto_guard, "")
    late_auto = once(late_auto, '        await _db(db.add_wallet_credit, user_id, -price)\n', '        await _db(db.add_wallet_credit, user_id, -price)\n' + auto_guard)
    yield "auto_guard_after_panel_debit_and_lowwallet", REMINDERS, late_auto, [f"{NEW}::test_transfer_native_auto_renewal"]

    connect_guard = '''    if await _db(
        service_is_composite,
        db,
        "custom" if is_custom else "config",
        config_id,
        row=row,
    ):
        logger.warning("Skipping composite service in legacy connect alert job.")
        return False, False
'''
    yield "connect_guard_missing", CONNECT, once(ca, connect_guard, ""), [f"{NATIVE}::test_native_direct_helper_narrow_row_refused"]
    yield "connect_guard_overstrict", CONNECT, once(ca, connect_guard, '    logger.warning("composite connect")\n    return False, False\n'), [f"{NEW}::test_transfer_native_notification"]
    late_connect = once(ca, connect_guard, "")
    late_connect = once(late_connect, '    info = await fetch_sub_info(row["link"])\n', '    info = await fetch_sub_info(row["link"])\n' + connect_guard)
    yield "connect_guard_after_fetch", CONNECT, late_connect, [f"{NATIVE}::test_native_direct_helper_narrow_row_refused"]
    yield "connect_wrong_source", CONNECT, once(ca, '"custom" if is_custom else "config",', '"config" if is_custom else "custom",'), [f"{NATIVE}::test_native_direct_helper_narrow_row_refused"]

    stock_guard = '''    if row_is_composite(admission_product):
        logger.warning("Skipping composite product in legacy low stock alert check.")
        return
'''
    yield "stock_guard_missing", STOCK, once(sa, stock_guard, ""), [f"{STOCK_TEST}::test_composite_direct_before_preflight_and_reset"]
    yield "stock_guard_overstrict", STOCK, once(sa, 'if row_is_composite(admission_product):', 'if True:'), [f"{STOCK_TEST}::test_direct_threshold_sql_and_repeat", f"{STOCK_TEST}::test_direct_fault_ordering_and_missing_product"]
    stock_late = once(sa, stock_guard, "")
    stock_late = once(stock_late, '    should_alert = db.check_low_stock_alert_state(product_id, stock, threshold)\n', '    should_alert = db.check_low_stock_alert_state(product_id, stock, threshold)\n' + stock_guard)
    yield "stock_guard_after_latch", STOCK, stock_late, [f"{STOCK_TEST}::test_composite_direct_before_preflight_and_reset"]
    stock_preflight = once(sa, stock_guard, "")
    stock_preflight = once(stock_preflight, '    should_alert = db.check_low_stock_alert_state(product_id, stock, threshold)\n', stock_guard + '    should_alert = db.check_low_stock_alert_state(product_id, stock, threshold)\n')
    yield "stock_guard_after_preflight", STOCK, stock_preflight, [f"{STOCK_TEST}::test_composite_direct_before_preflight_and_reset"]
    yield "stock_missing_product_overstrict", STOCK, once(sa, 'if row_is_composite(admission_product):', 'if admission_product is None or row_is_composite(admission_product):'), [f"{STOCK_TEST}::test_direct_fault_ordering_and_missing_product"]

    # Shared helper is unchanged production, mutated here through actual workers.
    yield "former_owner_marker_overstrict", IDENTITY, once(ident, 'if _row_get(order, "user_id") != expected_owner_id:', 'if False:'), [f"{NEW}::test_transfer_native_notification", f"{NEW}::test_transfer_native_auto_renewal"]
    yield "unassigned_origin_ignored", IDENTITY, once(ident, 'return allow_unowned and order_is_composite(db, order)', 'return False'), [f"{NEW}::test_native_unassigned_bank_origin"]
    yield "reverse_bank_origin_ignored", IDENTITY, once(ident, '"SELECT * FROM orders WHERE config_id = ?"', '"SELECT * FROM orders WHERE config_id = ? AND 0"'), [f"{NEW}::test_native_unassigned_bank_origin"]
    yield "forward_bank_origin_ignored", IDENTITY, in_function(ident, '_config_is_composite', lambda s: once(s, 'if order_id is not None:', 'if False:')), [f"{NEW}::test_native_unassigned_bank_origin"]
    yield "current_custom_origin_ignored", IDENTITY, once(ident, 'return _matching_order_is_composite(db, order_row, owner_id, allow_unowned=False)', 'return False'), [f"{NEW}::test_transfer_native_notification", f"{NEW}::test_transfer_native_auto_renewal"]
    yield "origin_product_ignored", IDENTITY, once(ident, 'return row_is_composite(db.get_product(product_id))', 'return False'), [f"{NEW}::test_transfer_native_notification", f"{NEW}::test_transfer_native_auto_renewal"]
    yield "origin_custom_product_ignored", IDENTITY, once(ident, 'return row_is_composite(db.get_custom_config_product(custom_product_id))', 'return False'), [f"{NEW}::test_transfer_native_notification", f"{NEW}::test_transfer_native_auto_renewal"]
    yield "supplied_row_marker_ignored", IDENTITY, in_function(ident, 'service_is_composite', lambda s: once(s, 'if row_is_composite(row):', 'if False:')), [f"{REM_TEST}::test_composite_reminder_candidate_refused"]

    lookup = "tests/integration/test_composite_stock_lookup_faults.py"
    fallback = '''        with db._get_conn() as conn:
            admission_product = conn.execute(
                "SELECT * FROM products WHERE id=?", (product_id,)
            ).fetchone()
'''
    yield "stock_lookup_fallback_ignored", STOCK, once(sa, fallback, "        admission_product = None\n"), [lookup]
    yield "stock_lookup_fallback_overstrict", STOCK, once(sa, fallback, "        return\n"), [lookup]
