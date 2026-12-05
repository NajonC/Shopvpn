"""T050-CG-P06 scratch-only executable reference and 36 independent rule-based mutants."""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

SOURCES = [
    "miniapp/server.py",
    "admin_panel/server.py",
]

PACKET = "tests/integration/test_composite_polymorphic_test_source_guards.py"
ROOT = Path(__file__).resolve().parent.parent

_t050i_spec = importlib.util.spec_from_file_location("t050i_verify", ROOT / "T050i/verify.py")
_t050i = importlib.util.module_from_spec(_t050i_spec)
_t050i_spec.loader.exec_module(_t050i)


def once(source: str, old: str, new: str) -> str:
    count = source.count(old)
    assert count == 1, (old[:80], count)
    return source.replace(old, new, 1)


def edit_fn(source: str, fn: str, old: str, new: str) -> str:
    nodes = [
        n
        for n in ast.walk(ast.parse(source))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn
    ]
    assert len(nodes) == 1, (fn, len(nodes))
    node = nodes[0]
    lines = source.splitlines(True)
    body = "".join(lines[node.lineno - 1 : node.end_lineno])
    assert body.count(old) == 1, (fn, old[:80], body.count(old))
    return (
        "".join(lines[: node.lineno - 1])
        + body.replace(old, new, 1)
        + "".join(lines[node.end_lineno :])
    )


# ---------------------------------------------------------------------------
# 1. miniapp/server.py reference
# ---------------------------------------------------------------------------

MA_POLY_HELPER = """
def _p6_is_comp(rec) -> bool:
    return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"


def _p6_resolve_custom_product(db, cc):
    if cc is None:
        return None
    pid = cc["product_id"] if "product_id" in cc.keys() else None
    if not pid:
        return None
    src = cc["source"] if "source" in cc.keys() else "custom_config"
    if src == "test":
        return db.get_test_config_plan(pid)
    return db.get_custom_config_product(pid)
"""

BANK_ORDERS_EXTRA = """        if operation == "api_orders":
            for _order in orders:
                _bank = db.get_order_configs(_order["id"]) if _order["status"] == "approved" else []
                if not _bank and _order["config_id"]:
                    _cfg = db.get_config_by_id(_order["config_id"])
                    _bank = [_cfg] if _cfg else []
                records.extend(c for c in _bank if c["assigned_user_id"] == user_id)
"""

BANK_SUB_EXTRA = """        if operation == "api_sub_info":
            for _order in orders:
                _bank = db.get_order_configs(_order["id"]) if _order["status"] == "approved" else []
                if not _bank and _order["config_id"]:
                    _cfg = db.get_config_by_id(_order["config_id"])
                    _bank = [_cfg] if _cfg else []
                records.extend(c for c in _bank if c["assigned_user_id"] == user_id and c["link"] == link)
"""

POLY_CUSTOM_EXTRA = """        if operation in {"api_custom_configs", "api_sub_info", "api_expiring", "api_custom_config_history"}:
            for _custom in customs:
                _cp = _p6_resolve_custom_product(db, _custom)
                if _cp is not None:
                    records.append(_cp)
"""

RETRIEVAL_GUARD = _t050i.GUARD.replace(
    "        for record in records:\n",
    BANK_ORDERS_EXTRA + BANK_SUB_EXTRA + POLY_CUSTOM_EXTRA + "        for record in records:\n",
    1,
)

MUTATION_GUARD = """    _p6_mut_op = getattr(request.scope.get("endpoint"), "__name__", "")
    if _p6_mut_op in {
        "api_delete_custom_config",
        "api_custom_config_toggle",
        "api_custom_config_rename",
        "api_custom_config_auto_renew",
        "api_custom_config_transfer",
        "api_custom_config_cut_access",
    }:
        _p6_mdb = tenant.db
        _p6_muid = tg_user["id"]
        try:
            _p6_mcid = int(request.path_params.get("custom_config_id"))
        except (ValueError, TypeError):
            _p6_mcid = None
        _p6_mcc = _p6_mdb.get_custom_config_owned(_p6_mcid, _p6_muid) if _p6_mcid is not None else None
        if _p6_mcc is not None:
            _p6_mrecs = [_p6_mcc]
            _p6_mprod = _p6_resolve_custom_product(_p6_mdb, _p6_mcc)
            if _p6_mprod is not None:
                _p6_mrecs.append(_p6_mprod)
            if _p6_mcc["order_id"]:
                _p6_mord = _p6_mdb.get_order(_p6_mcc["order_id"])
                if _p6_mord is not None and _p6_mord["user_id"] == _p6_muid:
                    _p6_mrecs.append(_p6_mord)
                    if _p6_mord["product_id"]:
                        _p6_moprod = _p6_mdb.get_product(_p6_mord["product_id"])
                        if _p6_moprod is not None:
                            _p6_mrecs.append(_p6_moprod)
            if any(_p6_is_comp(_r) for _r in _p6_mrecs):
                raise HTTPException(403, "Composite Mini App custom mutation is unsupported")
"""

TRIAL_GUARD = """    _p6_tr_op = getattr(request.scope.get("endpoint"), "__name__", "")
    if _p6_tr_op in {"api_test_config_status", "api_test_config_claim"}:
        _p6_tdb = tenant.db
        _p6_tuid = tg_user["id"]
        _p6_tplans = list(_p6_tdb.get_test_config_plans(active_only=True))
        _p6_trecs = []
        if _p6_tr_op == "api_test_config_status":
            _p6_trecs.extend(_p6_tplans)
            _p6_tuser = _p6_tdb.get_user(_p6_tuid)
            if _p6_tuser and _p6_tuser["test_used"] >= MAX_TEST_PER_USER:
                _p6_tcustom = _p6_tdb.get_test_custom_config_for_user(_p6_tuid)
                if _p6_tcustom is not None:
                    _p6_trecs.append(_p6_tcustom)
                    _p6_tpid = _p6_tcustom["product_id"] if "product_id" in _p6_tcustom.keys() else None
                    if _p6_tpid:
                        _p6_tplan = _p6_tdb.get_test_config_plan(_p6_tpid)
                        if _p6_tplan is not None:
                            _p6_trecs.append(_p6_tplan)
                else:
                    _p6_tstock = _p6_tdb.get_assigned_test_config(_p6_tuid)
                    if _p6_tstock is not None:
                        _p6_trecs.append(_p6_tstock)
        else:
            _p6_tbody = await request.json()
            _p6_trecs.append(_p6_tbody)
            if _p6_tbody.get("plan_id") is not None:
                _p6_trecs.extend(p for p in _p6_tplans if p["id"] == _p6_tbody["plan_id"])
            elif len(_p6_tplans) == 1:
                _p6_trecs.extend(_p6_tplans)
        if any(_p6_is_comp(_r) for _r in _p6_trecs):
            raise HTTPException(403, "Composite Mini App trial is unsupported")
"""


def build_miniapp_ref(src: str) -> str:
    src = once(
        src,
        "def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):",
        MA_POLY_HELPER
        + "\nasync def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):",
    )
    src = edit_fn(
        src,
        "get_verified_user",
        '    tg_user = result["user"]\n',
        '    tg_user = result["user"]\n' + RETRIEVAL_GUARD + MUTATION_GUARD + TRIAL_GUARD,
    )
    return src


# ---------------------------------------------------------------------------
# 2. admin_panel/server.py reference
# ---------------------------------------------------------------------------

WEB_POLY_HELPER = """
def _p6_web_is_comp(rec) -> bool:
    return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"


def _p6_web_resolve_custom_product(db_arg, cc):
    if cc is None:
        return None
    pid = cc["product_id"] if "product_id" in cc.keys() else None
    if not pid:
        return None
    src = cc["source"] if "source" in cc.keys() else "custom_config"
    if src == "test":
        return db_arg.get_test_config_plan(pid)
    return db_arg.get_custom_config_product(pid)


def _p6_web_check_custom_composite(db_arg, cc) -> None:
    recs = [cc]
    prod = _p6_web_resolve_custom_product(db_arg, cc)
    if prod is not None:
        recs.append(prod)
    if cc["order_id"]:
        order = db_arg.get_order(cc["order_id"])
        if order is not None:
            recs.append(order)
            if order["product_id"]:
                oprod = db_arg.get_product(order["product_id"])
                if oprod is not None:
                    recs.append(oprod)
    if any(_p6_web_is_comp(r) for r in recs):
        raise HTTPException(403, "Composite custom service admin mutation is unsupported")
"""

WEB_CHECK_CALL = "    _p6_web_check_custom_composite(db, cc)\n"


def build_admin_ref(src: str) -> str:
    src = once(
        src,
        "class AdminSvcTransferBody(BaseModel):",
        WEB_POLY_HELPER + "\nclass AdminSvcTransferBody(BaseModel):",
    )
    src = edit_fn(
        src,
        "api_admin_custom_config_transfer",
        '    if cc["source"] == "test":\n',
        WEB_CHECK_CALL + '    if cc["source"] == "test":\n',
    )
    src = edit_fn(
        src,
        "api_admin_custom_config_delete",
        '    if cc["source"] == "test":\n',
        WEB_CHECK_CALL + '    if cc["source"] == "test":\n',
    )
    return src


# ---------------------------------------------------------------------------
# Expected kills (36 independent mutants)
# ---------------------------------------------------------------------------

EXPECT: dict[str, list[tuple[str, str]]] = {
    # --- Group 1: Mini App 4 source='test'-permitting routes (17 mutants) ---
    "ma_customs_bypass": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[customs-test_only_active]", "200 == 403"),
    ],
    "ma_delete_bypass": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[delete-active_plan]", "200 == 403"),
    ],
    "ma_history_bypass": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[history-active_plan]", "200 == 403"),
    ],
    "ma_sub_info_bypass": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[sub_info-active_plan]", "200 == 403"),
    ],
    "ma_poly_always_ccp": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[customs-test_only_active]", "200 == 403"),
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[delete-active_plan]", "200 == 403"),
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[history-active_plan]", "200 == 403"),
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[sub_info-active_plan]", "200 == 403"),
        (f"{PACKET}::test_miniapp_polymorphic_test_source_numeric_collision_controls[test_collides_with_composite_ccp-customs]", "403 == 200"),
    ],
    "ma_poly_always_testplan": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_numeric_collision_controls[custom_collides_with_composite_testplan-customs]", "403 == 200"),
        (f"{PACKET}::test_miniapp_polymorphic_test_source_numeric_collision_controls[custom_collides_with_composite_testplan-delete]", "403 == 200"),
    ],
    "ma_poly_active_plans_only": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[customs-test_only_inactive]", "200 == 403"),
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[delete-inactive_plan]", "200 == 403"),
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[sub_info-inactive_plan]", "200 == 403"),
    ],
    "ma_customs_post_upsert": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[customs-test_only_active]", "auth upsert ran before refusal"),
    ],
    "ma_delete_after_provider": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[delete-active_plan]", "provider ran before refusal"),
    ],
    "ma_history_after_read": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[history-active_plan]", "history query ran before refusal"),
    ],
    "ma_sub_info_after_fetch": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[sub_info-active_plan]", "fetch_sub_info ran before refusal"),
    ],
    "ma_wrong_reason": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[customs-test_only_active]", "Unsupported service"),
    ],
    "ma_leak_canary": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_composite_refused[customs-test_only_active]", "SECRET-P6-"),
    ],
    "ma_delete_blocks_sibling": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_isolation_nondisclosure_and_premigration[delete_legacy_with_composite_test_sibling]", "403 == 200"),
    ],
    "ma_sub_info_blocks_sibling": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_isolation_nondisclosure_and_premigration[sub_info_legacy_with_composite_test_sibling]", "403 == 200"),
    ],
    "ma_delete_foreign_disclosure": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_isolation_nondisclosure_and_premigration[delete_foreign_composite_test_404]", "403 == 404"),
    ],
    "ma_history_foreign_disclosure": [
        (f"{PACKET}::test_miniapp_polymorphic_test_source_isolation_nondisclosure_and_premigration[history_foreign_composite_test_404]", "403 == 404"),
    ],
    # --- Group 2: Mini App api_expiring (3 mutants) ---
    "ma_expiring_checks_all_customs": [
        (f"{PACKET}::test_miniapp_expiring_test_source_exclusion_and_collision_controls[due_composite_test_excluded_does_not_block_due_legacy_custom]", "403 == 200"),
    ],
    "ma_expiring_custom_checks_testplan": [
        (f"{PACKET}::test_miniapp_expiring_test_source_exclusion_and_collision_controls[due_legacy_custom_collides_with_composite_testplan_allowed]", "403 == 200"),
    ],
    "ma_expiring_leaks_test_row": [
        (f"{PACKET}::test_miniapp_expiring_test_source_exclusion_and_collision_controls[due_composite_test_only_excluded_empty]", "SECRET-P6-EXP-LINK"),
    ],
    # --- Group 3: Owner Web admin delete & transfer (8 mutants) ---
    "web_del_omit_guard": [
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[active_composite_test_plan-delete]", "composite"),
    ],
    "web_xfer_omit_guard": [
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[active_composite_test_plan-transfer]", "composite"),
    ],
    "web_guard_after_test_check": [
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[active_composite_test_plan-delete]", "composite"),
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[active_composite_test_plan-transfer]", "composite"),
    ],
    "web_poly_always_ccp": [
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[active_composite_test_plan-delete]", "composite"),
        (f"{PACKET}::test_admin_web_polymorphic_test_source_collision_and_premigration_controls[legacy_test_collides_with_composite_ccp-delete]", "Composite custom service admin mutation is unsupported"),
    ],
    "web_poly_always_testplan": [
        (f"{PACKET}::test_admin_web_polymorphic_test_source_collision_and_premigration_controls[legacy_custom_collides_with_composite_testplan-delete]", "403 == 200"),
        (f"{PACKET}::test_admin_web_polymorphic_test_source_collision_and_premigration_controls[legacy_custom_collides_with_composite_testplan-transfer]", "403 == 200"),
    ],
    "web_poly_active_plans_only": [
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[inactive_composite_test_plan-delete]", "composite"),
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[inactive_composite_test_plan-transfer]", "composite"),
    ],
    "web_wrong_reason": [
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[active_composite_test_plan-delete]", "Unsupported admin action"),
    ],
    "web_leak_canary": [
        (f"{PACKET}::test_admin_web_polymorphic_test_source_composite_refused[active_composite_test_plan-delete]", "SECRET-P6-"),
    ],
    # --- Group 4: Mini App api_test_config_status (8 mutants) ---
    "trial_omit_owned_plan_lookup": [
        (f"{PACKET}::test_miniapp_test_config_status_inactive_composite_plan_refused[used_inactive_composite_plan]", "200 == 403"),
    ],
    "trial_owned_plan_active_only": [
        (f"{PACKET}::test_miniapp_test_config_status_inactive_composite_plan_refused[used_inactive_composite_plan]", "200 == 403"),
    ],
    "trial_omit_active_plans_check": [
        (f"{PACKET}::test_miniapp_test_config_status_inactive_composite_plan_refused[unused_active_composite_plan_mixed_with_legacy]", "200 == 403"),
    ],
    "trial_checks_all_inactive_plans_unused": [
        (f"{PACKET}::test_miniapp_test_config_status_controls_and_nondisclosure[unused_with_only_inactive_composite_plan_and_active_legacy]", "403 == 200"),
    ],
    "trial_owned_uses_ccp_collision": [
        (f"{PACKET}::test_miniapp_test_config_status_controls_and_nondisclosure[used_legacy_inactive_test_plan_collides_with_composite_ccp]", "403 == 200"),
    ],
    "trial_post_upsert": [
        (f"{PACKET}::test_miniapp_test_config_status_inactive_composite_plan_refused[used_inactive_composite_plan]", "auth upsert ran before refusal"),
    ],
    "trial_wrong_reason": [
        (f"{PACKET}::test_miniapp_test_config_status_inactive_composite_plan_refused[used_inactive_composite_plan]", "Unsupported trial"),
    ],
    "trial_leak_canary": [
        (f"{PACKET}::test_miniapp_test_config_status_inactive_composite_plan_refused[used_inactive_composite_plan]", "SECRET-P6-"),
    ],
}


def variants(ma_base: str, web_base: str):
    ma_ref = build_miniapp_ref(ma_base)
    web_ref = build_admin_ref(web_base)

    yield "reference", ma_ref, web_ref

    # --- Group 1: Mini App 4 source='test'-permitting routes (17 mutants) ---
    yield "ma_customs_bypass", edit_fn(
        ma_ref, "get_verified_user", "'api_custom_configs',", "'_disabled_api_custom_configs',"
    ), web_ref

    yield "ma_delete_bypass", edit_fn(
        ma_ref, "get_verified_user", '"api_delete_custom_config",', '"_disabled_api_delete_custom_config",'
    ), web_ref

    yield "ma_history_bypass", edit_fn(
        ma_ref, "get_verified_user", "'api_custom_config_history',", "'_disabled_api_custom_config_history',"
    ), web_ref

    yield "ma_sub_info_bypass", edit_fn(
        ma_ref, "get_verified_user", "'api_sub_info',", "'_disabled_api_sub_info',"
    ), web_ref

    yield "ma_poly_always_ccp", edit_fn(
        ma_ref,
        "_p6_resolve_custom_product",
        '    if src == "test":\n        return db.get_test_config_plan(pid)\n',
        "",
    ), web_ref

    yield "ma_poly_always_testplan", edit_fn(
        ma_ref,
        "_p6_resolve_custom_product",
        "    return db.get_custom_config_product(pid)",
        "    return db.get_test_config_plan(pid)",
    ), web_ref

    yield "ma_poly_active_plans_only", edit_fn(
        ma_ref,
        "_p6_resolve_custom_product",
        "        return db.get_test_config_plan(pid)",
        '        return next((p for p in db.get_test_config_plans(active_only=True) if p["id"] == pid), None)',
    ), web_ref

    yield "ma_customs_post_upsert", edit_fn(
        ma_ref, "get_verified_user", RETRIEVAL_GUARD, ""
    ).replace(
        '    return tg_user["id"], tenant.db, tenant\n',
        RETRIEVAL_GUARD + '    return tg_user["id"], tenant.db, tenant\n',
        1,
    ), web_ref

    ma_defer_del_no_upsert = edit_fn(
        ma_ref,
        "get_verified_user",
        '            if any(_p6_is_comp(_r) for _r in _p6_mrecs):\n                raise HTTPException(403, "Composite Mini App custom mutation is unsupported")',
        '            if any(_p6_is_comp(_r) for _r in _p6_mrecs):\n                return tg_user["id"], tenant.db, tenant',
    )
    yield "ma_delete_after_provider", edit_fn(
        ma_defer_del_no_upsert,
        "api_delete_custom_config",
        "    db.delete_owned_custom_config(custom_config_id, tg_id)\n",
        '    if _p6_is_comp(_p6_resolve_custom_product(db, cc_row)):\n        raise HTTPException(403, "Composite Mini App custom mutation is unsupported")\n    db.delete_owned_custom_config(custom_config_id, tg_id)\n',
    ), web_ref

    ma_defer_ret_no_upsert = edit_fn(
        ma_ref,
        "get_verified_user",
        '                raise HTTPException(403, "Composite Mini App retrieval is unsupported")',
        '                return tg_user["id"], tenant.db, tenant',
    )
    yield "ma_history_after_read", edit_fn(
        ma_defer_ret_no_upsert,
        "api_custom_config_history",
        "    rows = db.get_custom_config_history(cc[\"id\"])\n",
        '    rows = db.get_custom_config_history(cc["id"])\n    if _p6_is_comp(_p6_resolve_custom_product(db, cc)):\n        raise HTTPException(403, "Composite Mini App retrieval is unsupported")\n',
    ), web_ref

    yield "ma_sub_info_after_fetch", edit_fn(
        ma_defer_ret_no_upsert,
        "api_sub_info",
        "    info = await fetch_sub_info(link)\n",
        '    info = await fetch_sub_info(link)\n    if any(_p6_is_comp(_p6_resolve_custom_product(db, c)) for c in db.get_custom_configs_for_user(tg_id) if c["subscription_url"] == link):\n        raise HTTPException(403, "Composite Mini App retrieval is unsupported")\n',
    ), web_ref

    yield "ma_wrong_reason", edit_fn(
        ma_ref,
        "get_verified_user",
        'raise HTTPException(403, "Composite Mini App retrieval is unsupported")',
        'raise HTTPException(403, "Unsupported service")',
    ), web_ref

    yield "ma_leak_canary", edit_fn(
        ma_ref,
        "get_verified_user",
        'raise HTTPException(403, "Composite Mini App retrieval is unsupported")',
        'raise HTTPException(403, "Composite Mini App retrieval is unsupported: " + next((str(r["subscription_url"]) for r in customs if "subscription_url" in r.keys()), ""))',
    ), web_ref

    yield "ma_delete_blocks_sibling", edit_fn(
        ma_ref,
        "get_verified_user",
        '            _p6_mrecs = [_p6_mcc]',
        '            _p6_mrecs = [_p6_mcc] + [_p6_resolve_custom_product(_p6_mdb, _sc) for _sc in _p6_mdb.get_custom_configs_for_user(_p6_muid)]',
    ), web_ref

    yield "ma_sub_info_blocks_sibling", edit_fn(
        ma_ref,
        "get_verified_user",
        '                customs = [c for c in all_customs if c["subscription_url"] == link]',
        "                customs = all_customs",
    ), web_ref

    yield "ma_delete_foreign_disclosure", edit_fn(
        ma_ref,
        "get_verified_user",
        "_p6_mcc = _p6_mdb.get_custom_config_owned(_p6_mcid, _p6_muid) if _p6_mcid is not None else None",
        "_p6_mcc = _p6_mdb.get_custom_config_by_id(_p6_mcid) if _p6_mcid is not None else None",
    ), web_ref

    yield "ma_history_foreign_disclosure", edit_fn(
        ma_ref,
        "get_verified_user",
        "custom = db.get_custom_config_owned(custom_id, user_id) if custom_id is not None else None",
        "custom = db.get_custom_config_by_id(custom_id) if custom_id is not None else None",
    ), web_ref

    # --- Group 2: Mini App api_expiring (3 mutants) ---
    yield "ma_expiring_checks_all_customs", edit_fn(
        ma_ref,
        "get_verified_user",
        '                customs = [c for c in all_customs if any(r["product_id"] is None and r["config_id"] == c["id"] and r["link"] == c["subscription_url"] for r in rows)]',
        "                customs = all_customs",
    ), web_ref

    yield "ma_expiring_custom_checks_testplan", edit_fn(
        ma_ref,
        "get_verified_user",
        '            for _custom in customs:\n                _cp = _p6_resolve_custom_product(db, _custom)',
        '            for _custom in customs:\n                _cp = db.get_test_config_plan(_custom["product_id"]) if operation == "api_expiring" and _custom["product_id"] else _p6_resolve_custom_product(db, _custom)',
    ), web_ref

    yield "ma_expiring_leaks_test_row", edit_fn(
        ma_ref,
        "api_expiring",
        "    rows = db.get_expiring_configs_for_user(tg_id)\n",
        '    rows = list(db.get_expiring_configs_for_user(tg_id)) + [{"config_id": c["id"], "link": c["subscription_url"], "expires_at": c["expires_at"], "product_id": None, "custom_username": c["username"]} for c in db.get_custom_configs_for_user(tg_id) if c["source"] == "test"]\n',
    ), web_ref

    # --- Group 3: Owner Web admin delete & transfer (8 mutants) ---
    yield "web_del_omit_guard", ma_ref, edit_fn(
        web_ref, "api_admin_custom_config_delete", WEB_CHECK_CALL, ""
    )

    yield "web_xfer_omit_guard", ma_ref, edit_fn(
        web_ref, "api_admin_custom_config_transfer", WEB_CHECK_CALL, ""
    )

    web_after_test = edit_fn(
        edit_fn(
            web_ref,
            "api_admin_custom_config_delete",
            WEB_CHECK_CALL + '    if cc["source"] == "test":\n        raise HTTPException(403, "این قابلیت برای کانفیگ تست در دسترس نیست.")\n',
            '    if cc["source"] == "test":\n        raise HTTPException(403, "این قابلیت برای کانفیگ تست در دسترس نیست.")\n' + WEB_CHECK_CALL,
        ),
        "api_admin_custom_config_transfer",
        WEB_CHECK_CALL + '    if cc["source"] == "test":\n        raise HTTPException(403, "این قابلیت برای کانفیگ تست در دسترس نیست.")\n',
        '    if cc["source"] == "test":\n        raise HTTPException(403, "این قابلیت برای کانفیگ تست در دسترس نیست.")\n' + WEB_CHECK_CALL,
    )
    yield "web_guard_after_test_check", ma_ref, web_after_test

    yield "web_poly_always_ccp", ma_ref, edit_fn(
        web_ref,
        "_p6_web_resolve_custom_product",
        '    if src == "test":\n        return db_arg.get_test_config_plan(pid)\n',
        "",
    )

    yield "web_poly_always_testplan", ma_ref, edit_fn(
        web_ref,
        "_p6_web_resolve_custom_product",
        "    return db_arg.get_custom_config_product(pid)",
        "    return db_arg.get_test_config_plan(pid)",
    )

    yield "web_poly_active_plans_only", ma_ref, edit_fn(
        web_ref,
        "_p6_web_resolve_custom_product",
        "        return db_arg.get_test_config_plan(pid)",
        '        return next((p for p in db_arg.get_test_config_plans(active_only=True) if p["id"] == pid), None)',
    )

    yield "web_wrong_reason", ma_ref, edit_fn(
        web_ref,
        "_p6_web_check_custom_composite",
        'raise HTTPException(403, "Composite custom service admin mutation is unsupported")',
        'raise HTTPException(403, "Unsupported admin action")',
    )

    yield "web_leak_canary", ma_ref, edit_fn(
        web_ref,
        "_p6_web_check_custom_composite",
        'raise HTTPException(403, "Composite custom service admin mutation is unsupported")',
        'raise HTTPException(403, "Composite custom service admin mutation is unsupported: " + str(cc["subscription_url"]))',
    )

    # --- Group 4: Mini App api_test_config_status (8 mutants) ---
    yield "trial_omit_owned_plan_lookup", edit_fn(
        ma_ref,
        "get_verified_user",
        '                    if _p6_tpid:\n                        _p6_tplan = _p6_tdb.get_test_config_plan(_p6_tpid)\n                        if _p6_tplan is not None:\n                            _p6_trecs.append(_p6_tplan)',
        "                    if _p6_tpid:\n                        pass",
    ), web_ref

    yield "trial_owned_plan_active_only", edit_fn(
        ma_ref,
        "get_verified_user",
        "_p6_tplan = _p6_tdb.get_test_config_plan(_p6_tpid)",
        '_p6_tplan = next((p for p in _p6_tplans if p["id"] == _p6_tpid), None)',
    ), web_ref

    yield "trial_omit_active_plans_check", edit_fn(
        ma_ref,
        "get_verified_user",
        '        if _p6_tr_op == "api_test_config_status":\n            _p6_trecs.extend(_p6_tplans)\n',
        '        if _p6_tr_op == "api_test_config_status":\n            pass\n',
    ), web_ref

    yield "trial_checks_all_inactive_plans_unused", edit_fn(
        ma_ref,
        "get_verified_user",
        '        if _p6_tr_op == "api_test_config_status":\n            _p6_trecs.extend(_p6_tplans)\n',
        '        if _p6_tr_op == "api_test_config_status":\n            _p6_trecs.extend(_p6_tdb.get_test_config_plans(active_only=False))\n',
    ), web_ref

    yield "trial_owned_uses_ccp_collision", edit_fn(
        ma_ref,
        "get_verified_user",
        "_p6_tplan = _p6_tdb.get_test_config_plan(_p6_tpid)",
        "_p6_tplan = _p6_tdb.get_custom_config_product(_p6_tpid)",
    ), web_ref

    yield "trial_post_upsert", edit_fn(
        ma_ref, "get_verified_user", TRIAL_GUARD, ""
    ).replace(
        '    return tg_user["id"], tenant.db, tenant\n',
        TRIAL_GUARD + '    return tg_user["id"], tenant.db, tenant\n',
        1,
    ), web_ref

    yield "trial_wrong_reason", edit_fn(
        ma_ref,
        "get_verified_user",
        'raise HTTPException(403, "Composite Mini App trial is unsupported")',
        'raise HTTPException(403, "Unsupported trial")',
    ), web_ref

    yield "trial_leak_canary", edit_fn(
        ma_ref,
        "get_verified_user",
        'raise HTTPException(403, "Composite Mini App trial is unsupported")',
        'raise HTTPException(403, "Composite Mini App trial is unsupported: " + next((str(r["subscription_url"]) for r in _p6_trecs if "subscription_url" in r.keys()), ""))',
    ), web_ref
