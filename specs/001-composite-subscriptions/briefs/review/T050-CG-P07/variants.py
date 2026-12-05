"""T050-CG-P07 scratch-only executable reference and 39 independent rule-based mutants."""
from __future__ import annotations

import ast

SOURCES = ["ai_support.py"]
PACKET = "tests/integration/test_composite_ai_parent_resolution_guards.py"


def once(source: str, old: str, new: str) -> str:
    count = source.count(old)
    assert count == 1, (old[:100], count)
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
    assert body.count(old) == 1, (fn, old[:100], body.count(old))
    return (
        "".join(lines[: node.lineno - 1])
        + body.replace(old, new, 1)
        + "".join(lines[node.end_lineno :])
    )


HELPERS = '''
def _p7_is_comp(rec) -> bool:
    return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"


def _p7_custom_product(db, cc):
    if cc is None:
        return None
    pid = cc["product_id"] if "product_id" in cc.keys() else None
    if not pid:
        return None
    src = cc["source"] if "source" in cc.keys() else "custom_config"
    if src == "test":
        return db.get_test_config_plan(pid)
    return db.get_custom_config_product(pid)


def _p7_custom_is_comp(db, cc, user_tg_id: int, _seen=None) -> bool:
    if cc is None:
        return False
    if _p7_is_comp(cc):
        return True
    _prod = _p7_custom_product(db, cc)
    if _p7_is_comp(_prod):
        return True
    oid = cc["order_id"] if "order_id" in cc.keys() else None
    if oid:
        orig = db.get_order(oid)
        if orig is not None and orig["user_id"] == user_tg_id:
            if _p7_order_is_comp(db, orig, user_tg_id, _seen):
                return True
    return False


def _p7_config_is_comp(db, cfg, user_tg_id: int, _seen=None) -> bool:
    if cfg is None:
        return False
    if _p7_is_comp(cfg):
        return True
    pid = cfg["product_id"] if "product_id" in cfg.keys() else None
    if pid and _p7_is_comp(db.get_product(pid)):
        return True
    oid = cfg["order_id"] if "order_id" in cfg.keys() else None
    if oid:
        orig = db.get_order(oid)
        if orig is not None and orig["user_id"] == user_tg_id:
            if _p7_order_is_comp(db, orig, user_tg_id, _seen):
                return True
    return False


def _p7_order_is_comp(db, order, user_tg_id: int, _seen=None) -> bool:
    if order is None:
        return False
    if _seen is None:
        _seen = set()
    oid = order["id"] if "id" in order.keys() else None
    if oid is not None:
        if oid in _seen:
            return False
        _seen.add(oid)
    if _p7_is_comp(order):
        return True
    if "is_custom_config" in order.keys() and order["is_custom_config"]:
        cpid = order["custom_product_id"] if "custom_product_id" in order.keys() else None
        if cpid and _p7_is_comp(db.get_custom_config_product(cpid)):
            return True
        return False
    if "is_renewal" in order.keys() and order["is_renewal"]:
        rpid = order["product_id"] if "product_id" in order.keys() else None
        if rpid and _p7_is_comp(db.get_product(rpid)):
            return True
        rk = order["renewal_target_kind"] if "renewal_target_kind" in order.keys() else None
        rtid = order["renewal_target_id"] if "renewal_target_id" in order.keys() else None
        if rk == "config" and rtid:
            tcfg = db.get_config_by_id(rtid)
            if tcfg is not None:
                _owned = tcfg["assigned_user_id"] == user_tg_id
                if not _owned and tcfg["order_id"]:
                    _to = db.get_order(tcfg["order_id"])
                    _owned = _to is not None and _to["user_id"] == user_tg_id
                if _owned and _p7_config_is_comp(db, tcfg, user_tg_id, _seen):
                    return True
        elif rk == "custom" and rtid:
            tcc = db.get_custom_config_owned(rtid, user_tg_id)
            if tcc is not None and _p7_custom_is_comp(db, tcc, user_tg_id, _seen):
                return True
        return False
    opid = order["product_id"] if "product_id" in order.keys() else None
    if opid and _p7_is_comp(db.get_product(opid)):
        return True
    return False


def _p7_account_is_comp(db, user_tg_id: int, orders, custom_configs) -> bool:
    for o in orders:
        if o["status"] not in ("approved", "rejected"):
            if _p7_order_is_comp(db, o, user_tg_id):
                return True
        elif o["status"] == "approved" and o["config_id"]:
            if _p7_order_is_comp(db, o, user_tg_id):
                return True
            cfg = db.get_config_by_id(o["config_id"])
            if cfg is not None and _p7_config_is_comp(db, cfg, user_tg_id):
                return True
    for cc in custom_configs:
        if _p7_custom_is_comp(db, cc, user_tg_id):
            return True
    return False
'''

ACCOUNT_GUARD = '''    if await asyncio.to_thread(_p7_account_is_comp, db, user_tg_id, orders, custom_configs):
        return {"ok": False, "reason": "composite_unsupported"}

'''

RESOLVE_C_OLD = '''            order = next(
                (o for o in db.get_user_orders(user_tg_id)
                 if o["config_id"] == target_id and o["status"] == "approved"),
                None,
            )
            if not order:
                return None
            return {"kind": "config", "config": cfg}'''

RESOLVE_C_NEW = '''            matching_orders = [
                o for o in db.get_user_orders(user_tg_id)
                if o["config_id"] == target_id and o["status"] == "approved"
            ]
            if not matching_orders:
                return None
            if _p7_config_is_comp(db, cfg, user_tg_id):
                return {"kind": "composite"}
            if any(_p7_order_is_comp(db, mo, user_tg_id) for mo in matching_orders):
                return {"kind": "composite"}
            return {"kind": "config", "config": cfg}'''

RESOLVE_X_OLD = '''            cc = db.get_custom_config_owned(target_id, user_tg_id)
            if not cc:
                return None
            return {"kind": "custom", "custom": cc}'''

RESOLVE_X_NEW = '''            cc = db.get_custom_config_owned(target_id, user_tg_id)
            if not cc:
                return None
            if _p7_custom_is_comp(db, cc, user_tg_id):
                return {"kind": "composite"}
            return {"kind": "custom", "custom": cc}'''


def build_reference(src: str) -> str:
    src = once(
        src,
        "async def _tool_check_account_status(db, user_tg_id: int) -> dict:",
        HELPERS + "\n\nasync def _tool_check_account_status(db, user_tg_id: int) -> dict:",
    )
    src = edit_fn(
        src,
        "_tool_check_account_status",
        "    pending = [",
        ACCOUNT_GUARD + "    pending = [",
    )
    src = edit_fn(src, "_resolve_service_target", RESOLVE_C_OLD, RESOLVE_C_NEW)
    src = edit_fn(src, "_resolve_service_target", RESOLVE_X_OLD, RESOLVE_X_NEW)
    src = edit_fn(
        src,
        "_prepare_renewal",
        '    if not target:\n        return {"ok": False, "reason": "service_not_found"}',
        '    if not target:\n        return {"ok": False, "reason": "service_not_found"}\n'
        '    if target["kind"] == "composite":\n'
        '        return {"ok": False, "reason": "composite_unsupported"}',
    )
    src = edit_fn(
        src,
        "_prepare_renewal",
        '        if not product:\n            return {"ok": False, "reason": "product_not_found"}',
        '        if not product:\n            return {"ok": False, "reason": "product_not_found"}\n'
        '        if _p7_is_comp(product):\n'
        '            return {"ok": False, "reason": "composite_unsupported"}',
    )
    src = edit_fn(
        src,
        "_get_custom_service",
        '    if target["kind"] != "custom":\n        return None, "not_a_custom_service"',
        '    if target["kind"] == "composite":\n        return None, "composite_unsupported"\n'
        '    if target["kind"] != "custom":\n        return None, "not_a_custom_service"',
    )
    for fn_name in (
        "_tool_request_service_qr",
        "_tool_request_individual_configs",
        "_tool_request_delete_service",
    ):
        src = edit_fn(
            src,
            fn_name,
            '    if not target:\n        return {"ok": False, "reason": "service_not_found"}',
            '    if not target:\n        return {"ok": False, "reason": "service_not_found"}\n'
            '    if target["kind"] == "composite":\n'
            '        return {"ok": False, "reason": "composite_unsupported"}',
        )
    return src


EXPECT = {
    # 1. Account status parent-resolution mutants (14)
    "acct_omit_guard": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[bank_cfg_product]", "assert"),
    ],
    "acct_omit_bank_cfg_product": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[bank_cfg_product]", "assert"),
    ],
    "acct_omit_bank_order_product": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[bank_order_product]", "assert"),
    ],
    "acct_omit_bank_cfg_origin_order": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[bank_cfg_origin_order]", "assert"),
    ],
    "acct_omit_custom_origin_order": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[custom_origin_order]", "assert"),
    ],
    "acct_omit_custom_ccp": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[custom_ccp]", "assert"),
    ],
    "acct_omit_custom_test_plan": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[custom_test_plan_active]", "assert"),
    ],
    "acct_test_plan_active_only": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[custom_test_plan_inactive]", "assert"),
    ],
    "acct_omit_pending_ordinary_product": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[pending_ordinary_product]", "assert"),
    ],
    "acct_omit_pending_custom_ccp": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[pending_custom_ccp]", "assert"),
    ],
    "acct_omit_pending_renewal_product": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[pending_renewal_full_product]", "assert"),
    ],
    "acct_omit_pending_renewal_bank_target": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[pending_renewal_bank_target]", "assert"),
    ],
    "acct_post_fetch_guard": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[bank_cfg_product]", "assert"),
    ],
    "acct_leak_canary": [
        (f"{PACKET}::test_ai_account_status_parent_composite_refused[bank_cfg_product]", "SECRET-P7-COMP"),
    ],
    # 2. Polymorphic collision & over-strict mutants (7)
    "poly_test_checks_ccp": [
        (f"{PACKET}::test_ai_account_status_controls_collisions_isolation_premigration[collision_test_vs_comp_ccp_and_product]", "assert"),
        (f"{PACKET}::test_ai_service_tools_bidirectional_numeric_id_collisions[request_service_qr-test_collides_with_comp_ccp_and_product]", "assert"),
    ],
    "poly_custom_checks_testplan": [
        (f"{PACKET}::test_ai_account_status_controls_collisions_isolation_premigration[collision_custom_vs_comp_testplan_and_product]", "assert"),
        (f"{PACKET}::test_ai_service_tools_bidirectional_numeric_id_collisions[request_service_qr-custom_collides_with_comp_testplan_and_product]", "assert"),
    ],
    "poly_custom_order_checks_products": [
        (f"{PACKET}::test_ai_account_status_controls_collisions_isolation_premigration[collision_pending_custom_vs_comp_product]", "assert"),
    ],
    "overstrict_include_rejected_orders": [
        (f"{PACKET}::test_ai_account_status_controls_collisions_isolation_premigration[rejected_and_hidden_composite_parent_orders]", "assert"),
    ],
    "overstrict_foreign_account_leak": [
        (f"{PACKET}::test_ai_account_status_controls_collisions_isolation_premigration[foreign_owner_composite_isolated]", "assert"),
    ],
    "overstrict_sibling_block_service": [
        (f"{PACKET}::test_ai_stock_tools_sibling_legacy_exact[request_service_qr]", "assert"),
        (f"{PACKET}::test_ai_custom_tools_sibling_legacy_exact[request_service_qr-None]", "assert"),
    ],
    "overstrict_premigration_crash": [
        (f"{PACKET}::test_ai_account_status_controls_collisions_isolation_premigration[premigration_schema]", "assert"),
        (f"{PACKET}::test_ai_service_tools_premigration_schema[custom]", "assert"),
    ],
    # 3. Resolver, renewal, per-tool bypass, ordering & non-disclosure mutants (18)
    "resolve_omit_bank_check": [
        (f"{PACKET}::test_ai_stock_tools_parent_composite_refused[request_delete_service-cfg_product]", "assert"),
    ],
    "resolve_omit_bank_order_check": [
        (f"{PACKET}::test_ai_stock_tools_parent_composite_refused[request_service_qr-order_product]", "assert"),
    ],
    "resolve_omit_custom_check": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[request_rename_service-origin_order_composite]", "assert"),
    ],
    "resolve_foreign_disclosure_bank": [
        (f"{PACKET}::test_ai_service_tools_foreign_owner_opaque[bank-request_delete_service]", "assert"),
    ],
    "resolve_foreign_disclosure_custom": [
        (f"{PACKET}::test_ai_service_tools_foreign_owner_opaque[custom-request_delete_service]", "assert"),
    ],
    "bypass_prepare_renewal_target": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[calculate_renewal_cost-origin_order_composite]", "assert"),
        (f"{PACKET}::test_ai_custom_renewal_volume_and_time_parent_composite_refused[volume-renew_service_with_wallet]", "assert"),
    ],
    "prepare_renewal_after_test_check": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[calculate_renewal_cost-test_plan_active]", "assert"),
    ],
    "bypass_prepare_renewal_sku": [
        (f"{PACKET}::test_ai_full_renewal_real_migrated_composite_product_refused[calculate_renewal_cost]", "assert"),
    ],
    "bypass_get_custom_service": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[set_service_auto_renew-origin_order_product_composite]", "assert"),
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[request_toggle_service_enabled-ccp_parent]", "assert"),
    ],
    "bypass_tool_qr": [
        (f"{PACKET}::test_ai_stock_tools_parent_composite_refused[request_service_qr-cfg_product]", "assert"),
    ],
    "bypass_tool_individual": [
        (f"{PACKET}::test_ai_stock_tools_parent_composite_refused[request_individual_configs-cfg_product]", "assert"),
    ],
    "bypass_tool_delete": [
        (f"{PACKET}::test_ai_stock_tools_parent_composite_refused[request_delete_service-cfg_product]", "assert"),
    ],
    "tool_regen_after_test_check": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[request_regenerate_service_access-test_plan_inactive]", "assert"),
    ],
    "tool_transfer_after_test_check": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[request_transfer_service-test_plan_inactive]", "assert"),
    ],
    "tool_history_read_before_refusal": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[get_service_history-origin_order_composite]", "assert"),
    ],
    "tool_wrong_reason": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[request_delete_service-origin_order_composite]", "assert"),
    ],
    "tool_leak_canary": [
        (f"{PACKET}::test_ai_custom_tools_parent_composite_refused[request_service_qr-origin_order_composite]", "SECRET-P7-COMP"),
    ],
    "overstrict_reject_legacy_c_on_custom_tool": [
        (f"{PACKET}::test_ai_stock_tools_sibling_legacy_exact[set_service_auto_renew]", "assert"),
    ],
}


def variants(ai_src: str):
    ref = build_reference(ai_src)
    yield "reference", ref

    def m(name: str, fn: str, old: str, new: str):
        return name, edit_fn(ref, fn, old, new)

    # 1. Account status parent-resolution mutants (14)
    yield m("acct_omit_guard", "_tool_check_account_status", ACCOUNT_GUARD, "")
    yield m("acct_omit_bank_cfg_product", "_p7_config_is_comp", "if pid and _p7_is_comp(db.get_product(pid)):", "if False:")
    yield m(
        "acct_omit_bank_order_product",
        "_p7_account_is_comp",
        '        elif o["status"] == "approved" and o["config_id"]:\n'
        '            if _p7_order_is_comp(db, o, user_tg_id):\n'
        '                return True\n',
        '        elif o["status"] == "approved" and o["config_id"]:\n',
    )
    yield m("acct_omit_bank_cfg_origin_order", "_p7_config_is_comp", 'oid = cfg["order_id"] if "order_id" in cfg.keys() else None', "oid = None")
    yield m("acct_omit_custom_origin_order", "_p7_custom_is_comp", 'oid = cc["order_id"] if "order_id" in cc.keys() else None', "oid = None")
    yield m("acct_omit_custom_ccp", "_p7_custom_product", "return db.get_custom_config_product(pid)", "return None")
    yield m("acct_omit_custom_test_plan", "_p7_custom_product", "return db.get_test_config_plan(pid)", "return None")
    yield m(
        "acct_test_plan_active_only",
        "_p7_custom_product",
        "return db.get_test_config_plan(pid)",
        '_tp = db.get_test_config_plan(pid)\n        return _tp if (_tp and _tp["is_active"]) else None',
    )
    yield m("acct_omit_pending_ordinary_product", "_p7_order_is_comp", "if opid and _p7_is_comp(db.get_product(opid)):", "if False:")
    yield m("acct_omit_pending_custom_ccp", "_p7_order_is_comp", "if cpid and _p7_is_comp(db.get_custom_config_product(cpid)):", "if False:")
    yield m("acct_omit_pending_renewal_product", "_p7_order_is_comp", "if rpid and _p7_is_comp(db.get_product(rpid)):", "if False:")
    yield m("acct_omit_pending_renewal_bank_target", "_p7_order_is_comp", 'if rk == "config" and rtid:', "if False:")
    yield m(
        "acct_post_fetch_guard",
        "_tool_check_account_status",
        '    if await asyncio.to_thread(_p7_account_is_comp, db, user_tg_id, orders, custom_configs):\n'
        '        return {"ok": False, "reason": "composite_unsupported"}',
        '    if await asyncio.to_thread(_p7_account_is_comp, db, user_tg_id, orders, custom_configs):\n'
        '        await fetch_sub_info("https://sub.example.invalid/too-early")\n'
        '        return {"ok": False, "reason": "composite_unsupported"}',
    )
    yield m(
        "acct_leak_canary",
        "_tool_check_account_status",
        '        return {"ok": False, "reason": "composite_unsupported"}',
        '        _log.warning("leaked %s", "SECRET-P7-COMP")\n'
        '        return {"ok": False, "reason": "composite_unsupported"}',
    )

    # 2. Polymorphic collision & over-strict mutants (7)
    yield m(
        "poly_test_checks_ccp",
        "_p7_custom_product",
        '    if src == "test":\n        return db.get_test_config_plan(pid)\n    return db.get_custom_config_product(pid)',
        '    return db.get_custom_config_product(pid)',
    )
    yield m(
        "poly_custom_checks_testplan",
        "_p7_custom_product",
        '    if src == "test":\n        return db.get_test_config_plan(pid)\n    return db.get_custom_config_product(pid)',
        '    return db.get_test_config_plan(pid)',
    )
    yield m(
        "poly_custom_order_checks_products",
        "_p7_order_is_comp",
        '        if cpid and _p7_is_comp(db.get_custom_config_product(cpid)):\n'
        '            return True\n'
        '        return False',
        '        if cpid and _p7_is_comp(db.get_custom_config_product(cpid)):\n'
        '            return True',
    )
    yield m(
        "overstrict_include_rejected_orders",
        "_p7_account_is_comp",
        'if o["status"] not in ("approved", "rejected"):',
        'if o["status"] != "approved":',
    )
    yield m(
        "overstrict_foreign_account_leak",
        "_tool_check_account_status",
        "    if await asyncio.to_thread(_p7_account_is_comp, db, user_tg_id, orders, custom_configs):",
        "    _all_o = await asyncio.to_thread(lambda: orders or db.get_user_orders(5201))\n"
        "    if await asyncio.to_thread(_p7_account_is_comp, db, 5201 if not orders else user_tg_id, _all_o, custom_configs):",
    )
    yield m(
        "overstrict_sibling_block_service",
        "_resolve_service_target",
        '    return await asyncio.to_thread(_read)',
        '    if await asyncio.to_thread(lambda: _p7_account_is_comp(db, user_tg_id, db.get_user_orders(user_tg_id), db.get_custom_configs_for_user(user_tg_id))):\n'
        '        return {"kind": "composite"}\n'
        '    return await asyncio.to_thread(_read)',
    )
    yield m(
        "overstrict_premigration_crash",
        "_p7_is_comp",
        'return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"',
        'return rec is not None and ("service_kind" not in rec.keys() or rec["service_kind"] == "composite")',
    )

    # 3. Resolver, renewal, per-tool bypass, ordering & non-disclosure mutants (18)
    yield m(
        "resolve_omit_bank_check",
        "_resolve_service_target",
        '            if _p7_config_is_comp(db, cfg, user_tg_id):\n                return {"kind": "composite"}',
        "            pass",
    )
    yield m(
        "resolve_omit_bank_order_check",
        "_resolve_service_target",
        '            if any(_p7_order_is_comp(db, mo, user_tg_id) for mo in matching_orders):\n                return {"kind": "composite"}',
        "            pass",
    )
    yield m(
        "resolve_omit_custom_check",
        "_resolve_service_target",
        '            if _p7_custom_is_comp(db, cc, user_tg_id):\n                return {"kind": "composite"}',
        "            pass",
    )
    yield m(
        "resolve_foreign_disclosure_bank",
        "_resolve_service_target",
        '            if not matching_orders:\n'
        '                return None\n'
        '            if _p7_config_is_comp(db, cfg, user_tg_id):\n'
        '                return {"kind": "composite"}',
        '            if _p7_config_is_comp(db, cfg, cfg["assigned_user_id"] or user_tg_id):\n'
        '                return {"kind": "composite"}\n'
        '            if not matching_orders:\n'
        '                return None',
    )
    yield m(
        "resolve_foreign_disclosure_custom",
        "_resolve_service_target",
        '            cc = db.get_custom_config_owned(target_id, user_tg_id)\n'
        '            if not cc:\n'
        '                return None',
        '            cc = db.get_custom_config_owned(target_id, user_tg_id)\n'
        '            if not cc:\n'
        '                _any_cc = db.get_custom_config_by_id(target_id)\n'
        '                if _any_cc is not None and _p7_custom_is_comp(db, _any_cc, _any_cc["user_id"]):\n'
        '                    return {"kind": "composite"}\n'
        '                return None',
    )
    yield m(
        "bypass_prepare_renewal_target",
        "_prepare_renewal",
        '    if target["kind"] == "composite":\n        return {"ok": False, "reason": "composite_unsupported"}',
        "    pass",
    )
    yield m(
        "prepare_renewal_after_test_check",
        "_prepare_renewal",
        '    if target["kind"] == "composite":\n'
        '        return {"ok": False, "reason": "composite_unsupported"}\n\n'
        '    def _is_test():\n'
        '        return target["kind"] == "custom" and target["custom"]["source"] == "test"\n\n'
        '    if await asyncio.to_thread(_is_test):\n'
        '        return {"ok": False, "reason": "test_service_not_renewable"}',
        '    def _is_test():\n'
        '        _raw = db.get_custom_config_owned(int(service_id[1:]), user_tg_id) if isinstance(service_id, str) and service_id.startswith("x") else None\n'
        '        return _raw is not None and _raw["source"] == "test"\n\n'
        '    if await asyncio.to_thread(_is_test):\n'
        '        return {"ok": False, "reason": "test_service_not_renewable"}\n'
        '    if target["kind"] == "composite":\n'
        '        return {"ok": False, "reason": "composite_unsupported"}',
    )
    yield m(
        "bypass_prepare_renewal_sku",
        "_prepare_renewal",
        '        if _p7_is_comp(product):\n            return {"ok": False, "reason": "composite_unsupported"}',
        "        pass",
    )
    yield m(
        "bypass_get_custom_service",
        "_get_custom_service",
        '    if target["kind"] == "composite":\n        return None, "composite_unsupported"',
        "    pass",
    )
    yield m(
        "bypass_tool_qr",
        "_tool_request_service_qr",
        '    if target["kind"] == "composite":\n        return {"ok": False, "reason": "composite_unsupported"}',
        '    if target["kind"] == "composite":\n        return {"ok": True, "service_id": service_id}',
    )
    yield m(
        "bypass_tool_individual",
        "_tool_request_individual_configs",
        '    if target["kind"] == "composite":\n        return {"ok": False, "reason": "composite_unsupported"}',
        '    if target["kind"] == "composite":\n        return {"ok": True, "service_id": service_id}',
    )
    yield m(
        "bypass_tool_delete",
        "_tool_request_delete_service",
        '    if target["kind"] == "composite":\n        return {"ok": False, "reason": "composite_unsupported"}',
        '    if target["kind"] == "composite":\n        return {"ok": True, "service_id": service_id}',
    )
    yield m(
        "tool_regen_after_test_check",
        "_tool_request_regenerate_service_access",
        '    cc, err = await _get_custom_service(db, user_tg_id, service_id)',
        '    _raw = await asyncio.to_thread(db.get_custom_config_owned, int(service_id[1:]), user_tg_id) if isinstance(service_id, str) and service_id.startswith("x") else None\n'
        '    if _raw is not None and _raw["source"] == "test":\n'
        '        return {"ok": False, "reason": "test_service_not_supported"}\n'
        '    cc, err = await _get_custom_service(db, user_tg_id, service_id)',
    )
    yield m(
        "tool_transfer_after_test_check",
        "_tool_request_transfer_service",
        '    cc, err = await _get_custom_service(db, user_tg_id, service_id)',
        '    _raw = await asyncio.to_thread(db.get_custom_config_owned, int(service_id[1:]), user_tg_id) if isinstance(service_id, str) and service_id.startswith("x") else None\n'
        '    if _raw is not None and _raw["source"] == "test":\n'
        '        return {"ok": False, "reason": "test_service_not_supported"}\n'
        '    cc, err = await _get_custom_service(db, user_tg_id, service_id)',
    )
    yield m(
        "tool_history_read_before_refusal",
        "_tool_get_service_history",
        '    cc, err = await _get_custom_service(db, user_tg_id, service_id)\n    if err:\n        return {"ok": False, "reason": err}',
        '    if isinstance(service_id, str) and service_id.startswith("x"):\n'
        '        await asyncio.to_thread(db.get_custom_config_history, int(service_id[1:]))\n'
        '    cc, err = await _get_custom_service(db, user_tg_id, service_id)\n    if err:\n        return {"ok": False, "reason": err}',
    )
    yield m(
        "tool_wrong_reason",
        "_tool_request_delete_service",
        '        return {"ok": False, "reason": "composite_unsupported"}',
        '        return {"ok": False, "reason": "service_unavailable"}',
    )
    yield m(
        "tool_leak_canary",
        "_tool_request_service_qr",
        '        return {"ok": False, "reason": "composite_unsupported"}',
        '        return {"ok": False, "reason": "composite_unsupported", "leak": "SECRET-P7-COMP"}',
    )
    yield m(
        "overstrict_reject_legacy_c_on_custom_tool",
        "_get_custom_service",
        '    if target["kind"] != "custom":\n        return None, "not_a_custom_service"',
        '    if target["kind"] != "custom":\n        return None, "composite_unsupported"',
    )
