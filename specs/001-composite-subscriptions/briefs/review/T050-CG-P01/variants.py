"""T050-CG-P01 scratch-only executable reference and independent rule mutations.

Keeps database.py 100% UNPATCHED so all 7 native SQL selectors (6147, 6170,
6214, 6236, 6314, 6330, 7204) run verbatim on real migrated, optional, and
pre-migration schemas.
"""
import ast

SOURCES = ["renewal_reminders.py", "connect_alerts.py"]
EXPECT = {}

HELPER = '''
def _p1_is_composite_row(row):
    return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"


def _p1_order_is_composite(db, order_id):
    if order_id is None:
        return False
    order = db.get_order(order_id)
    if order is None:
        return False
    if _p1_is_composite_row(order):
        return True
    if order["product_id"] and _p1_is_composite_row(db.get_product(order["product_id"])):
        return True
    if "custom_product_id" in order.keys() and order["custom_product_id"] is not None:
        if _p1_is_composite_row(db.get_custom_config_product(order["custom_product_id"])):
            return True
    return False


def _p1_bank_is_composite(db, config_id):
    cfg = db.get_config_by_id(config_id)
    if cfg is None:
        return False
    if _p1_is_composite_row(cfg):
        return True
    if cfg["product_id"] and _p1_is_composite_row(db.get_product(cfg["product_id"])):
        return True
    if "order_id" in cfg.keys() and cfg["order_id"] is not None:
        if _p1_order_is_composite(db, cfg["order_id"]):
            return True
    with db._get_conn() as conn:
        rev_rows = conn.execute("SELECT id FROM orders WHERE config_id=?", (config_id,)).fetchall()
    if any(_p1_order_is_composite(db, r["id"]) for r in rev_rows):
        return True
    return False


def _p1_custom_is_composite(db, custom_id):
    with db._get_conn() as conn:
        cc = conn.execute("SELECT * FROM custom_configs WHERE id=?", (custom_id,)).fetchone()
    if cc is None:
        return False
    if _p1_is_composite_row(cc):
        return True
    if cc["order_id"] is not None and _p1_order_is_composite(db, cc["order_id"]):
        return True
    source = cc["source"] if "source" in cc.keys() else "custom_config"
    pid = cc["product_id"] if "product_id" in cc.keys() else None
    if pid is not None:
        if source == "test":
            if _p1_is_composite_row(db.get_test_config_plan(pid)):
                return True
        else:
            if _p1_is_composite_row(db.get_custom_config_product(pid)):
                return True
    return False


def _p1_row_is_composite(db, row, is_custom):
    if _p1_is_composite_row(row):
        return True
    if is_custom:
        row_id = row["id"] if "id" in row.keys() else row["config_id"]
        return _p1_custom_is_composite(db, row_id)
    return _p1_bank_is_composite(db, row["config_id"])

'''

REMINDER_GUARD = '''    _is_custom_row = (mark_fn == db.mark_custom_config_renewal_reminder_sent)
    if await _db(_p1_row_is_composite, db, row, _is_custom_row):
        logger.warning("Composite record refused by legacy renewal job")
        return False
'''

VOLUME_GUARD = '''    _is_custom_row = (mark_fn == db.mark_custom_config_volume_reminder_sent)
    if await _db(_p1_row_is_composite, db, row, _is_custom_row):
        logger.warning("Composite record refused by legacy volume job")
        return False
'''

AUTO_GUARD = '''        if await _db(_p1_row_is_composite, db, row, True):
            logger.warning("Composite record refused by legacy auto job")
            continue
'''

CONNECT_GUARD = '''    if await _db(_p1_row_is_composite, db, row, is_custom):
        logger.warning("Composite record refused by legacy connect job")
        return False, False
'''


def once(text, before, after):
    assert text.count(before) == 1, (before, text.count(before))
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


AUTO_FILE = "tests/integration/test_composite_t051_auto_renewal_native_sql.py"
REM_FILE = "tests/integration/test_composite_t051_reminder_connect_native_sql.py"


def variants(rr_src, ca_src):
    EXPECT.clear()
    rr_ref = HELPER + change_func(
        change_func(
            change_func(
                rr_src,
                "_send_single_reminder",
                lambda s: once(s, '    user_id = row["assigned_user_id"]', REMINDER_GUARD + '    user_id = row["assigned_user_id"]'),
            ),
            "_send_single_volume_reminder",
            lambda s: once(s, '    user_id = row["assigned_user_id"]', VOLUME_GUARD + '    user_id = row["assigned_user_id"]'),
        ),
        "check_and_process_auto_renewals",
        lambda s: once(s, '        user_id = row["user_id"]', AUTO_GUARD + '        user_id = row["user_id"]'),
    )
    ca_ref = HELPER + change_func(
        ca_src,
        "_process_row",
        lambda s: once(s, '    user_id = row["assigned_user_id"]', CONNECT_GUARD + '    user_id = row["assigned_user_id"]'),
    )
    ast.parse(rr_ref)
    ast.parse(ca_ref)
    yield "reference", rr_ref, ca_ref

    def emit(name, rr, ca, targets):
        assert (rr, ca) != (rr_ref, ca_ref), name
        ast.parse(rr)
        ast.parse(ca)
        EXPECT[name] = targets
        return name, rr, ca

    # --- Bank parent-resolution mutations (in renewal_reminders.py helper) ---
    yield emit(
        "bank_omit_product",
        change_func(rr_ref, "_p1_bank_is_composite", lambda s: once(s, 'if cfg["product_id"] and _p1_is_composite_row(db.get_product(cfg["product_id"])):', "if False:")),
        ca_ref,
        [(f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-expiry]", "t051 native bank composite refused")],
    )
    yield emit(
        "bank_omit_forward_order",
        change_func(rr_ref, "_p1_bank_is_composite", lambda s: once(s, 'if "order_id" in cfg.keys() and cfg["order_id"] is not None:', "if False:")),
        ca_ref,
        [(f"{REM_FILE}::test_native_bank_parent_composite_refused[forward_order_marked-expiry]", "t051 native bank composite refused")],
    )
    yield emit(
        "bank_omit_order_product",
        change_func(rr_ref, "_p1_order_is_composite", lambda s: once(s, 'if order["product_id"] and _p1_is_composite_row(db.get_product(order["product_id"])):', "if False:")),
        ca_ref,
        [
            (f"{REM_FILE}::test_native_bank_parent_composite_refused[forward_order_product_marked-expiry]", "t051 native bank composite refused"),
            (f"{REM_FILE}::test_native_custom_parent_composite_refused[order_product_marked-expiry]", "t051 native custom composite refused"),
            (f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-order_product_marked]", "t051 native auto-renewal parent composite refused"),
        ],
    )
    yield emit(
        "bank_omit_reverse_order",
        change_func(rr_ref, "_p1_bank_is_composite", lambda s: once(s, 'if any(_p1_order_is_composite(db, r["id"]) for r in rev_rows):', "if False:")),
        ca_ref,
        [(f"{REM_FILE}::test_native_bank_parent_composite_refused[reverse_order_marked-expiry]", "t051 native bank composite refused")],
    )
    yield emit(
        "bank_wrong_table_custom",
        change_func(rr_ref, "_p1_row_is_composite", lambda s: once(s, 'return _p1_bank_is_composite(db, row["config_id"])', 'return _p1_custom_is_composite(db, row["config_id"])')),
        ca_ref,
        [
            (f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[migrated_pool_custom_id_collision-expiry]", "t051 native permitted control"),
            (f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-expiry]", "t051 native bank composite refused"),
        ],
    )

    # --- Custom parent-resolution mutations ---
    yield emit(
        "custom_omit_order",
        change_func(rr_ref, "_p1_custom_is_composite", lambda s: once(s, 'if cc["order_id"] is not None and _p1_order_is_composite(db, cc["order_id"]):', "if False:")),
        ca_ref,
        [
            (f"{REM_FILE}::test_native_custom_parent_composite_refused[order_marked-expiry]", "t051 native custom composite refused"),
            (f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-order_marked]", "t051 native auto-renewal parent composite refused"),
        ],
    )
    yield emit(
        "custom_omit_direct_ccp",
        change_func(rr_ref, "_p1_custom_is_composite", lambda s: once(s, 'if _p1_is_composite_row(db.get_custom_config_product(pid)):', "if False:")),
        ca_ref,
        [
            (f"{REM_FILE}::test_native_custom_parent_composite_refused[custom_product_direct_marked-expiry]", "t051 native custom composite refused"),
            (f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-custom_product_direct_marked]", "t051 native auto-renewal parent composite refused"),
        ],
    )
    yield emit(
        "custom_omit_order_ccp",
        change_func(rr_ref, "_p1_order_is_composite", lambda s: once(s, 'if _p1_is_composite_row(db.get_custom_config_product(order["custom_product_id"])):', "if False:")),
        ca_ref,
        [
            (f"{REM_FILE}::test_native_custom_parent_composite_refused[order_custom_product_marked-expiry]", "t051 native custom composite refused"),
            (f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-order_custom_product_marked]", "t051 native auto-renewal parent composite refused"),
        ],
    )
    yield emit(
        "custom_wrong_table_bank",
        change_func(rr_ref, "_p1_row_is_composite", lambda s: once(s, 'return _p1_custom_is_composite(db, row_id)', 'return _p1_bank_is_composite(db, row_id)')),
        ca_ref,
        [
            (f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[migrated_custom_pool_id_collision-expiry]", "t051 native permitted control"),
            (f"{REM_FILE}::test_native_custom_parent_composite_refused[order_marked-expiry]", "t051 native custom composite refused"),
        ],
    )
    yield emit(
        "custom_wrong_namespace_products",
        change_func(rr_ref, "_p1_custom_is_composite", lambda s: once(s, "db.get_custom_config_product(pid)", "db.get_product(pid)")),
        ca_ref,
        [
            (f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[migrated_custom_product_namespace_collision-expiry]", "t051 native permitted control"),
            (f"{AUTO_FILE}::test_auto_renewal_native_legacy_and_collision_controls[custom_vs_product_test_collision]", "t051 native auto-renewal permitted control"),
        ],
    )
    yield emit(
        "custom_wrong_namespace_testplan",
        change_func(rr_ref, "_p1_custom_is_composite", lambda s: once(s, "db.get_custom_config_product(pid)", "db.get_test_config_plan(pid)")),
        ca_ref,
        [
            (f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[migrated_custom_product_namespace_collision-expiry]", "t051 native permitted control"),
            (f"{AUTO_FILE}::test_auto_renewal_native_legacy_and_collision_controls[custom_vs_product_test_collision]", "t051 native auto-renewal permitted control"),
        ],
    )

    # --- Auto-renewal polymorphic test plan & money/low-balance mutations ---
    yield emit(
        "auto_omit_test_plan",
        change_func(rr_ref, "_p1_custom_is_composite", lambda s: once(s, 'if _p1_is_composite_row(db.get_test_config_plan(pid)):', "if False:")),
        ca_ref,
        [(f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-test_plan_marked]", "t051 native auto-renewal parent composite refused")],
    )
    yield emit(
        "auto_wrong_test_namespace",
        change_func(rr_ref, "_p1_custom_is_composite", lambda s: once(s, "db.get_test_config_plan(pid)", "db.get_custom_config_product(pid)")),
        ca_ref,
        [
            (f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-test_plan_marked]", "t051 native auto-renewal parent composite refused"),
            (f"{AUTO_FILE}::test_auto_renewal_native_legacy_and_collision_controls[test_vs_custom_product_collision]", "t051 native auto-renewal permitted control"),
        ],
    )
    yield emit(
        "auto_omit_gate",
        change_func(rr_ref, "check_and_process_auto_renewals", lambda s: once(s, AUTO_GUARD, "")),
        ca_ref,
        [(f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-order_marked]", "t051 native auto-renewal parent composite refused")],
    )
    yield emit(
        "auto_late_after_low_balance",
        change_func(
            rr_ref,
            "check_and_process_auto_renewals",
            lambda s: once(once(s, AUTO_GUARD, ""), '        server = await _db(db.get_panel_server', AUTO_GUARD + '        server = await _db(db.get_panel_server'),
        ),
        ca_ref,
        [(f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[5000-order_marked]", "t051 native auto-renewal parent composite refused")],
    )
    yield emit(
        "auto_late_after_panel",
        change_func(
            rr_ref,
            "check_and_process_auto_renewals",
            lambda s: once(once(s, AUTO_GUARD, ""), "        await _db(db.add_wallet_credit, user_id, -price)", AUTO_GUARD + "        await _db(db.add_wallet_credit, user_id, -price)"),
        ),
        ca_ref,
        [(f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-order_marked]", "t051 native auto-renewal parent composite refused")],
    )
    yield emit(
        "auto_abort_batch",
        change_func(rr_ref, "check_and_process_auto_renewals", lambda s: once(s, AUTO_GUARD, AUTO_GUARD.replace("continue", "return renewed"))),
        ca_ref,
        [(f"{AUTO_FILE}::test_auto_renewal_native_mixed_batch_continues_to_legacy[order_marked]", "t051 native auto-renewal mixed batch skips composite")],
    )
    yield emit(
        "auto_no_warning",
        change_func(rr_ref, "check_and_process_auto_renewals", lambda s: once(s, '            logger.warning("Composite record refused by legacy auto job")\n', "")),
        ca_ref,
        [(f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-order_marked]", "t051 native auto-renewal explicit sanitized refusal")],
    )
    yield emit(
        "auto_leak_secret",
        change_func(
            rr_ref,
            "check_and_process_auto_renewals",
            lambda s: once(s, 'logger.warning("Composite record refused by legacy auto job")', 'logger.warning("Composite auto refused %s", row["subscription_url"])'),
        ),
        ca_ref,
        [(f"{AUTO_FILE}::test_auto_renewal_native_parent_composite_refused[50000-order_marked]", "t051 native auto-renewal sanitized log excludes secret fields")],
    )
    yield emit(
        "auto_overstrict_legacy",
        change_func(rr_ref, "check_and_process_auto_renewals", lambda s: once(s, "if await _db(_p1_row_is_composite, db, row, True):", "if True:")),
        ca_ref,
        [(f"{AUTO_FILE}::test_auto_renewal_native_legacy_and_collision_controls[migrated_legacy_sufficient]", "t051 native auto-renewal permitted control")],
    )
    yield emit(
        "auto_overstrict_premigration",
        change_func(
            rr_ref,
            "_p1_order_is_composite",
            lambda s: once(s, "if _p1_is_composite_row(order):", 'if "service_kind" not in order.keys() or _p1_is_composite_row(order):'),
        ),
        ca_ref,
        [
            (f"{AUTO_FILE}::test_auto_renewal_native_legacy_and_collision_controls[pre_migration_schema]", "t051 native auto-renewal permitted control"),
            (f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[pre_migration_pool-expiry]", "t051 native permitted control"),
            (f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[pre_migration_custom-expiry]", "t051 native permitted control"),
        ],
    )

    # --- Per-worker reminder & connect mutations ---
    worker_specs = [
        (
            "renewal",
            True,
            "_send_single_reminder",
            "check_and_send_renewal_reminders",
            REMINDER_GUARD,
            "expiry",
            '    info = await fetch_sub_info(row["link"])\n',
            "    settings = await _db(db.get_renewal_settings)",
            "return True",
            "0",
        ),
        (
            "volume",
            True,
            "_send_single_volume_reminder",
            "check_and_send_volume_reminders",
            VOLUME_GUARD,
            "volume",
            '    info = await fetch_sub_info(row["link"])\n',
            "    settings = await _db(db.get_volume_reminder_settings)",
            "return True",
            "0",
        ),
        (
            "connect",
            False,
            "_process_row",
            "check_and_send_connect_alerts",
            CONNECT_GUARD,
            "connect",
            '    info = await fetch_sub_info(row["link"])\n',
            None,
            "return True, False",
            "(0, 0)",
        ),
    ]

    for label, in_rr, helper_fn, top_fn, guard_src, job_param, fetch_line, null_user_anchor, false_ret, zero_ret in worker_specs:
        base_src = rr_ref if in_rr else ca_ref

        def make(new_src):
            return (new_src, ca_ref) if in_rr else (rr_ref, new_src)

        yield emit(
            f"{label}_omit_gate",
            *make(change_func(base_src, helper_fn, lambda s, g=guard_src: once(s, g, ""))),
            [
                (f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-{job_param}]", "t051 native bank composite refused"),
                (f"{REM_FILE}::test_native_direct_helper_narrow_row_refused[pool-{job_param}]", "t051 native direct helper composite refused"),
            ],
        )
        yield emit(
            f"{label}_late_after_fetch",
            *make(change_func(base_src, helper_fn, lambda s, g=guard_src, f=fetch_line: once(once(s, g, ""), f, f + g))),
            [(f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-{job_param}]", "t051 native bank composite refused")],
        )
        if null_user_anchor is not None:
            yield emit(
                f"{label}_late_after_null_user_mark",
                *make(change_func(base_src, helper_fn, lambda s, g=guard_src, a=null_user_anchor: once(once(s, g, ""), a, g + a))),
                [(f"{REM_FILE}::test_native_bank_null_user_composite_refused[{job_param}]", "t051 native bank null-user composite refused")],
            )
        warn_stmt = f'        logger.warning("Composite record refused by legacy {label} job")\n'
        yield emit(
            f"{label}_no_warning",
            *make(change_func(base_src, helper_fn, lambda s, w=warn_stmt: once(s, w, ""))),
            [(f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-{job_param}]", "t051 native explicit sanitized refusal")],
        )
        yield emit(
            f"{label}_wrong_warning_marker",
            *make(change_func(base_src, helper_fn, lambda s, l=label: once(s, f"legacy {l} job", "legacy other job"))),
            [(f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-{job_param}]", "t051 native explicit sanitized refusal")],
        )
        yield emit(
            f"{label}_leak_secret",
            *make(
                change_func(
                    base_src,
                    helper_fn,
                    lambda s, l=label: once(
                        s,
                        f'logger.warning("Composite record refused by legacy {l} job")',
                        f'logger.warning("Composite {l} refused %s", row["link"])',
                    ),
                )
            ),
            [(f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-{job_param}]", "t051 native explicit sanitized refusal")],
        )
        ret_old = "return False, False" if label == "connect" else "return False"
        yield emit(
            f"{label}_false_success",
            *make(change_func(base_src, helper_fn, lambda s, g=guard_src, ro=ret_old, rn=false_ret: once(s, g, g.replace(ro, rn)))),
            [(f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-{job_param}]", "t051 native bank composite refused")],
        )
        yield emit(
            f"{label}_abort_batch",
            *make(
                change_func(
                    base_src,
                    top_fn,
                    lambda s, zr=zero_ret: once(
                        s,
                        "    for row in rows:\n",
                        f"    for row in rows:\n        if await _db(_p1_row_is_composite, db, row, False):\n            return {zr}\n",
                    ),
                )
            ),
            [(f"{REM_FILE}::test_native_mixed_batch_continues_to_legacy[pool-{job_param}]", "t051 native mixed batch skips composite")],
        )
        cond = "if await _db(_p1_row_is_composite, db, row, is_custom):" if label == "connect" else "if await _db(_p1_row_is_composite, db, row, _is_custom_row):"
        yield emit(
            f"{label}_overstrict_legacy",
            *make(change_func(base_src, helper_fn, lambda s, c=cond: once(s, c, "if True:"))),
            [(f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[pre_migration_pool-{job_param}]", "t051 native permitted control")],
        )

    # --- Connect-alerts specific mutations: bank/custom/no_connect/premigration in connect_alerts.py ---
    yield emit(
        "connect_omit_no_connect_guard",
        rr_ref,
        change_func(
            ca_ref,
            "_process_row",
            lambda s: once(s, "if await _db(_p1_row_is_composite, db, row, is_custom):", 'if settings["connect_enabled"] and await _db(_p1_row_is_composite, db, row, is_custom):'),
        ),
        [(f"{REM_FILE}::test_native_bank_parent_composite_refused[product_marked-no_connect]", "t051 native bank composite refused")],
    )
    yield emit(
        "connect_bank_omit_reverse_order",
        rr_ref,
        change_func(ca_ref, "_p1_bank_is_composite", lambda s: once(s, 'if any(_p1_order_is_composite(db, r["id"]) for r in rev_rows):', "if False:")),
        [(f"{REM_FILE}::test_native_bank_parent_composite_refused[reverse_order_marked-connect]", "t051 native bank composite refused")],
    )
    yield emit(
        "connect_custom_omit_order",
        rr_ref,
        change_func(ca_ref, "_p1_custom_is_composite", lambda s: once(s, 'if cc["order_id"] is not None and _p1_order_is_composite(db, cc["order_id"]):', "if False:")),
        [(f"{REM_FILE}::test_native_custom_parent_composite_refused[order_marked-connect]", "t051 native custom composite refused")],
    )
    yield emit(
        "connect_wrong_table_collision",
        rr_ref,
        change_func(ca_ref, "_p1_row_is_composite", lambda s: once(s, 'return _p1_bank_is_composite(db, row["config_id"])', 'return _p1_custom_is_composite(db, row["config_id"])')),
        [(f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[migrated_pool_custom_id_collision-connect]", "t051 native permitted control")],
    )
    yield emit(
        "connect_overstrict_premigration",
        rr_ref,
        change_func(
            ca_ref,
            "_p1_order_is_composite",
            lambda s: once(s, "if _p1_is_composite_row(order):", 'if "service_kind" not in order.keys() or _p1_is_composite_row(order):'),
        ),
        [(f"{REM_FILE}::test_native_legacy_collision_and_premigration_controls[pre_migration_pool-connect]", "t051 native permitted control")],
    )
