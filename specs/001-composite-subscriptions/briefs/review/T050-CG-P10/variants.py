"""T050-CG-P10 scratch-only executable reference and 39 independent rule-based mutants."""
from __future__ import annotations

import ast

SOURCES = ["admin_panel/server.py", "handlers_admin.py"]
PACKET = "tests/integration/test_composite_admin_stock_and_staff_review_guards.py"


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


WEB_GUARD = (
    '    _p10_prod = db.get_product(product_id)\n'
    '    if _p10_prod is not None and "service_kind" in _p10_prod.keys() and _p10_prod["service_kind"] == "composite":\n'
    '        raise HTTPException(403, "composite_unsupported")\n'
)

ADMIN_HELPERS = '''    def _p10_is_comp(rec) -> bool:
        return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"

    def _p10_can_review_composite(user_id: int) -> bool:
        return bool(is_main_bot and owner_only(user_id))

    def _p10_custom_product(cc):
        if cc is None:
            return None
        pid = cc["product_id"] if "product_id" in cc.keys() else None
        if not pid:
            return None
        src = cc["source"] if "source" in cc.keys() else "custom_config"
        if src == "test":
            return db.get_test_config_plan(pid)
        return db.get_custom_config_product(pid)

    def _p10_custom_is_comp(cc, owner_uid: int, _seen=frozenset()) -> bool:
        if cc is None:
            return False
        if _p10_is_comp(cc):
            return True
        if _p10_is_comp(_p10_custom_product(cc)):
            return True
        oid = cc["order_id"] if "order_id" in cc.keys() else None
        if oid:
            orig = db.get_order(oid)
            if orig is not None and orig["user_id"] == owner_uid:
                if _p10_order_is_comp(orig, _seen):
                    return True
        return False

    def _p10_config_is_comp(cfg, owner_uid: int, _seen=frozenset()) -> bool:
        if cfg is None:
            return False
        if _p10_is_comp(cfg):
            return True
        pid = cfg["product_id"] if "product_id" in cfg.keys() else None
        if pid and _p10_is_comp(db.get_product(pid)):
            return True
        oid = cfg["order_id"] if "order_id" in cfg.keys() else None
        if oid:
            orig = db.get_order(oid)
            if orig is not None and orig["user_id"] == owner_uid:
                if _p10_order_is_comp(orig, _seen):
                    return True
        cid = cfg["id"] if "id" in cfg.keys() else None
        if cid is not None:
            for orig in db.get_user_orders(owner_uid):
                if "config_id" in orig.keys() and orig["config_id"] == cid:
                    if _p10_order_is_comp(orig, _seen):
                        return True
        return False

    def _p10_order_is_comp(order, _seen=frozenset()) -> bool:
        if order is None:
            return False
        if _p10_is_comp(order):
            return True
        oid = order["id"] if "id" in order.keys() else None
        if oid is not None:
            if oid in _seen:
                return False
            _seen = _seen | {oid}
        owner_uid = order["user_id"] if "user_id" in order.keys() else None
        if "is_renewal" in order.keys() and order["is_renewal"]:
            rtk = order["renewal_target_kind"] if "renewal_target_kind" in order.keys() else None
            rti = order["renewal_target_id"] if "renewal_target_id" in order.keys() else None
            if rtk == "custom" and rti:
                return _p10_custom_is_comp(db.get_custom_config_by_id(rti), owner_uid, _seen)
            if rtk == "config" and rti:
                return _p10_config_is_comp(db.get_config_by_id(rti), owner_uid, _seen)
            return False
        if "is_custom_config" in order.keys() and order["is_custom_config"]:
            cpid = order["custom_product_id"] if "custom_product_id" in order.keys() else None
            if cpid and _p10_is_comp(db.get_custom_config_product(cpid)):
                return True
            return False
        opid = order["product_id"] if "product_id" in order.keys() else None
        if opid and _p10_is_comp(db.get_product(opid)):
            return True
        return False

'''

TG_MENU_FILTER = (
    '        _p10_raw_count = len(products)\n'
    '        products = [p for p in products if not _p10_is_comp(p)]\n'
    '        if len(products) < _p10_raw_count:\n'
    '            logger.warning("composite_unsupported: excluded composite products from stock-add menu")\n'
    '            if not products:\n'
    '                await call.answer("هیچ محصول غیر-composite برای افزودن کانفیگ وجود ندارد.", show_alert=True)\n'
    '                return\n'
)

TG_PICK_GUARD = (
    '        _p10_prod = await asyncio.to_thread(db.get_product, product_id)\n'
    '        if _p10_is_comp(_p10_prod):\n'
    '            await call.answer("این محصول composite است و از بانک کانفیگ پشتیبانی نمی‌کند.", show_alert=True)\n'
    '            return\n'
)

TG_PROC_GUARD = (
    '        _p10_prod = await asyncio.to_thread(db.get_product, product_id)\n'
    '        if _p10_is_comp(_p10_prod):\n'
    '            await message.answer("⛔️ این محصول composite است و افزودن لینک بانکی برای آن مجاز نیست.")\n'
    '            return\n'
)

TG_QUEUE_FILTER = (
    '        if not _p10_can_review_composite(call.from_user.id):\n'
    '            _p10_before = len(orders)\n'
    '            orders = [o for o in orders if not _p10_order_is_comp(o)]\n'
    '            if len(orders) < _p10_before:\n'
    '                logger.warning("composite_unsupported: omitted composite pending orders for non-owner staff")\n'
)

TG_VIEW_GUARD = (
    '        if not _p10_can_review_composite(call.from_user.id) and _p10_order_is_comp(order):\n'
    '            await call.answer("⛔️ بررسی سفارش composite فقط برای مالک اصلی مجاز است.", show_alert=True)\n'
    '            return\n'
)


def build_reference(web_src: str, admin_src: str) -> tuple[str, str]:
    web_ref = edit_fn(
        web_src,
        "api_add_configs",
        "    links = [l.strip() for l in body.links.splitlines() if l.strip()]\n",
        WEB_GUARD + "    links = [l.strip() for l in body.links.splitlines() if l.strip()]\n",
    )

    admin_ref = once(admin_src, "    def owner_only(user_id: int) -> bool:\n", ADMIN_HELPERS + "    def owner_only(user_id: int) -> bool:\n")
    admin_ref = edit_fn(
        admin_ref,
        "cb_admin_add_configs",
        "        if not products:\n",
        TG_MENU_FILTER + "        if not products:\n",
    )
    admin_ref = edit_fn(
        admin_ref,
        "cb_pick_product_for_configs",
        "        await state.update_data(product_id=product_id)\n",
        TG_PICK_GUARD + "        await state.update_data(product_id=product_id)\n",
    )
    admin_ref = edit_fn(
        admin_ref,
        "process_add_configs",
        '        links = [line for line in (message.text or "").splitlines() if line.strip()]\n',
        TG_PROC_GUARD + '        links = [line for line in (message.text or "").splitlines() if line.strip()]\n',
    )
    admin_ref = edit_fn(
        admin_ref,
        "cb_admin_pending_orders",
        "        if not orders:\n",
        TG_QUEUE_FILTER + "        if not orders:\n",
    )
    admin_ref = edit_fn(
        admin_ref,
        "cb_view_order",
        '        product = (await asyncio.to_thread(db.get_product, order["product_id"]))\n',
        TG_VIEW_GUARD + '        product = (await asyncio.to_thread(db.get_product, order["product_id"]))\n',
    )
    return web_ref, admin_ref


EXPECT = {
    # 1. Web api_add_configs (8)
    "omit_web_add_configs_guard": [
        (f"{PACKET}::test_web_api_add_configs_composite_product_refused[owner]", "assert"),
        (f"{PACKET}::test_web_api_add_configs_composite_product_refused[staff_catalog]", "assert"),
    ],
    "web_add_configs_no_reason": [
        (f"{PACKET}::test_web_api_add_configs_composite_product_refused[owner]", "assert"),
    ],
    "web_add_configs_wrong_status": [
        (f"{PACKET}::test_web_api_add_configs_composite_product_refused[owner]", "assert"),
    ],
    "late_web_add_configs_after_insert": [
        (f"{PACKET}::test_web_api_add_configs_composite_product_refused[owner]", "assert"),
    ],
    "late_web_add_configs_after_audit": [
        (f"{PACKET}::test_web_api_add_configs_composite_product_refused[owner]", "assert"),
    ],
    "web_add_configs_leaks_link": [
        (f"{PACKET}::test_web_api_add_configs_composite_product_refused[owner]", "assert"),
    ],
    "overstrict_web_add_configs_legacy": [
        (f"{PACKET}::test_web_api_add_configs_legacy_and_controls[owner_legacy_with_composite_sibling]", "assert"),
    ],
    "overstrict_web_add_configs_premigration": [
        (f"{PACKET}::test_web_api_add_configs_legacy_and_controls[premigration_legacy]", "assert"),
    ],
    # 2. Telegram stock-add callers (12)
    "omit_tg_add_configs_menu_filter": [
        (f"{PACKET}::test_tg_admin_add_configs_menu_excludes_composite[9001-mixed]", "assert"),
        (f"{PACKET}::test_tg_admin_add_configs_menu_excludes_composite[9101-only_composite]", "assert"),
    ],
    "omit_tg_add_configs_menu_diagnostic": [
        (f"{PACKET}::test_tg_admin_add_configs_menu_excludes_composite[9001-mixed]", "assert"),
    ],
    "tg_add_configs_all_composite_no_reason": [
        (f"{PACKET}::test_tg_admin_add_configs_menu_excludes_composite[9001-only_composite]", "assert"),
    ],
    "tg_add_configs_all_composite_sets_fsm": [
        (f"{PACKET}::test_tg_admin_add_configs_menu_excludes_composite[9001-only_composite]", "assert"),
    ],
    "omit_tg_pick_product_guard": [
        (f"{PACKET}::test_tg_pick_product_for_configs_composite_refused[9001]", "assert"),
        (f"{PACKET}::test_tg_pick_product_for_configs_composite_refused[9101]", "assert"),
    ],
    "tg_pick_product_no_reason": [
        (f"{PACKET}::test_tg_pick_product_for_configs_composite_refused[9001]", "assert"),
    ],
    "late_tg_pick_product_after_fsm": [
        (f"{PACKET}::test_tg_pick_product_for_configs_composite_refused[9001]", "assert"),
    ],
    "omit_tg_process_add_configs_guard": [
        (f"{PACKET}::test_tg_process_add_configs_composite_refused[9001]", "assert"),
        (f"{PACKET}::test_tg_process_add_configs_composite_refused[9101]", "assert"),
    ],
    "tg_process_add_configs_no_reason": [
        (f"{PACKET}::test_tg_process_add_configs_composite_refused[9001]", "assert"),
    ],
    "late_tg_process_after_insert": [
        (f"{PACKET}::test_tg_process_add_configs_composite_refused[9001]", "assert"),
    ],
    "late_tg_process_clears_fsm": [
        (f"{PACKET}::test_tg_process_add_configs_composite_refused[9001]", "assert"),
    ],
    "overstrict_tg_stock_add_legacy": [
        (f"{PACKET}::test_tg_stock_add_legacy_roles_collisions_premigration[pick_legacy]", "assert"),
        (f"{PACKET}::test_tg_stock_add_legacy_roles_collisions_premigration[process_legacy_with_dup]", "assert"),
    ],
    # 3. Non-owner pending-order review & owner exception (19)
    "omit_pending_orders_staff_filter": [
        (f"{PACKET}::test_pending_orders_queue_omits_composite_for_non_owner_staff[main_admin-order_marked-mixed]", "assert"),
        (f"{PACKET}::test_pending_orders_queue_omits_composite_for_non_owner_staff[main_support-ordinary_product-only_composite]", "assert"),
    ],
    "omit_pending_orders_diagnostic": [
        (f"{PACKET}::test_pending_orders_queue_omits_composite_for_non_owner_staff[main_admin-order_marked-mixed]", "assert"),
    ],
    "overstrict_pending_orders_hide_owner": [
        (f"{PACKET}::test_owner_manual_payment_exception_preserved[queue-order_marked-photo]", "assert"),
        (f"{PACKET}::test_owner_manual_payment_exception_preserved[queue-ordinary_product-photo]", "assert"),
    ],
    "allow_reseller_owner_pending_orders": [
        (f"{PACKET}::test_pending_orders_queue_omits_composite_for_non_owner_staff[reseller_owner-order_marked-mixed]", "assert"),
    ],
    "omit_view_order_staff_guard": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-order_marked-photo]", "assert"),
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_support-ordinary_product-document]", "assert"),
    ],
    "view_order_staff_no_reason": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-order_marked-photo]", "assert"),
    ],
    "late_view_order_after_receipt": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-order_marked-photo]", "assert"),
    ],
    "late_view_order_after_caption": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-order_marked-none]", "assert"),
    ],
    "view_order_leaks_receipt_canary": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-order_marked-photo]", "assert"),
    ],
    "overstrict_view_order_block_owner": [
        (f"{PACKET}::test_owner_manual_payment_exception_preserved[view-order_marked-photo]", "assert"),
        (f"{PACKET}::test_owner_manual_payment_exception_preserved[view-ordinary_product-photo]", "assert"),
    ],
    "allow_reseller_owner_view_order": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[reseller_owner-order_marked-photo]", "assert"),
    ],
    "omit_order_ordinary_product": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-ordinary_product-photo]", "assert"),
    ],
    "omit_order_custom_ccp": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-custom_ccp-photo]", "assert"),
    ],
    "omit_order_renewal_custom_origin": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-renewal_custom_origin-photo]", "assert"),
    ],
    "omit_order_renewal_bank_product": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-renewal_bank_cfg_product-photo]", "assert"),
    ],
    "order_renewal_test_plan_active_only": [
        (f"{PACKET}::test_view_order_refuses_composite_for_non_owner_staff[main_admin-renewal_test_plan_inactive-photo]", "assert"),
    ],
    "poly_order_custom_checks_products": [
        (f"{PACKET}::test_staff_legacy_pending_orders_and_collisions_preserved[collision_custom_order_vs_comp_product]", "assert"),
    ],
    "poly_order_test_checks_ccp": [
        (f"{PACKET}::test_staff_legacy_pending_orders_and_collisions_preserved[collision_renewal_test_vs_comp_ccp]", "assert"),
    ],
    "overstrict_order_premigration": [
        (f"{PACKET}::test_staff_legacy_pending_orders_and_collisions_preserved[premigration_staff_queue_and_view]", "assert"),
    ],
}


def variants(web_src: str, admin_src: str):
    web_ref, admin_ref = build_reference(web_src, admin_src)
    yield "reference", web_ref, admin_ref

    def mw(name: str, fn: str, old: str, new: str):
        return name, edit_fn(web_ref, fn, old, new), admin_ref

    def ma(name: str, fn: str, old: str, new: str):
        return name, web_ref, edit_fn(admin_ref, fn, old, new)

    # 1. Web api_add_configs (8)
    yield mw("omit_web_add_configs_guard", "api_add_configs", WEB_GUARD, "")
    yield mw("web_add_configs_no_reason", "api_add_configs", 'raise HTTPException(403, "composite_unsupported")', 'raise HTTPException(403, "forbidden")')
    yield mw("web_add_configs_wrong_status", "api_add_configs", 'raise HTTPException(403, "composite_unsupported")', 'raise HTTPException(400, "composite_unsupported")')
    v_web_late1 = edit_fn(web_ref, "api_add_configs", WEB_GUARD, "")
    v_web_late1 = edit_fn(
        v_web_late1,
        "api_add_configs",
        "    added, duplicates = db.add_configs(product_id, links)\n",
        "    added, duplicates = db.add_configs(product_id, links)\n" + WEB_GUARD,
    )
    yield "late_web_add_configs_after_insert", v_web_late1, admin_ref
    v_web_late2 = edit_fn(web_ref, "api_add_configs", WEB_GUARD, "")
    v_web_late2 = edit_fn(
        v_web_late2,
        "api_add_configs",
        '    return {"added": added, "duplicates": duplicates}',
        WEB_GUARD + '    return {"added": added, "duplicates": duplicates}',
    )
    yield "late_web_add_configs_after_audit", v_web_late2, admin_ref
    yield mw(
        "web_add_configs_leaks_link",
        "api_add_configs",
        'raise HTTPException(403, "composite_unsupported")',
        'raise HTTPException(403, f"composite_unsupported: {body.links}")',
    )
    yield mw(
        "overstrict_web_add_configs_legacy",
        "api_add_configs",
        'if _p10_prod is not None and "service_kind" in _p10_prod.keys() and _p10_prod["service_kind"] == "composite":',
        "if _p10_prod is not None:",
    )
    yield mw(
        "overstrict_web_add_configs_premigration",
        "api_add_configs",
        'if _p10_prod is not None and "service_kind" in _p10_prod.keys() and _p10_prod["service_kind"] == "composite":',
        'if _p10_prod is not None and ("service_kind" not in _p10_prod.keys() or _p10_prod["service_kind"] == "composite"):',
    )

    # 2. Telegram stock-add callers (12)
    yield ma("omit_tg_add_configs_menu_filter", "cb_admin_add_configs", TG_MENU_FILTER, "")
    yield ma(
        "omit_tg_add_configs_menu_diagnostic",
        "cb_admin_add_configs",
        '            logger.warning("composite_unsupported: excluded composite products from stock-add menu")\n',
        "",
    )
    yield ma(
        "tg_add_configs_all_composite_no_reason",
        "cb_admin_add_configs",
        'await call.answer("هیچ محصول غیر-composite برای افزودن کانفیگ وجود ندارد.", show_alert=True)',
        'await call.answer("ابتدا باید یک محصول بسازید.", show_alert=True)',
    )
    yield ma(
        "tg_add_configs_all_composite_sets_fsm",
        "cb_admin_add_configs",
        '            if not products:\n'
        '                await call.answer("هیچ محصول غیر-composite برای افزودن کانفیگ وجود ندارد.", show_alert=True)\n'
        '                return',
        '            if not products:\n'
        '                await state.set_state(AdminAddConfigs.waiting_product)\n'
        '                await call.answer("هیچ محصول غیر-composite برای افزودن کانفیگ وجود ندارد.", show_alert=True)\n'
        '                return',
    )
    yield ma("omit_tg_pick_product_guard", "cb_pick_product_for_configs", TG_PICK_GUARD, "")
    yield ma(
        "tg_pick_product_no_reason",
        "cb_pick_product_for_configs",
        'await call.answer("این محصول composite است و از بانک کانفیگ پشتیبانی نمی‌کند.", show_alert=True)',
        'await call.answer("درخواست نامعتبر است.", show_alert=True)',
    )
    v_pick_late = edit_fn(admin_ref, "cb_pick_product_for_configs", TG_PICK_GUARD, "")
    v_pick_late = edit_fn(
        v_pick_late,
        "cb_pick_product_for_configs",
        "        await state.set_state(AdminAddConfigs.waiting_links)\n",
        "        await state.set_state(AdminAddConfigs.waiting_links)\n" + TG_PICK_GUARD,
    )
    yield "late_tg_pick_product_after_fsm", web_ref, v_pick_late
    yield ma("omit_tg_process_add_configs_guard", "process_add_configs", TG_PROC_GUARD, "")
    yield ma(
        "tg_process_add_configs_no_reason",
        "process_add_configs",
        'await message.answer("⛔️ این محصول composite است و افزودن لینک بانکی برای آن مجاز نیست.")',
        'await message.answer("⛔️ خطا در پردازش درخواست.")',
    )
    v_proc_late1 = edit_fn(admin_ref, "process_add_configs", TG_PROC_GUARD, "")
    v_proc_late1 = edit_fn(
        v_proc_late1,
        "process_add_configs",
        "        added_count, duplicate_count = (await asyncio.to_thread(db.add_configs, product_id, links))\n",
        "        added_count, duplicate_count = (await asyncio.to_thread(db.add_configs, product_id, links))\n" + TG_PROC_GUARD,
    )
    yield "late_tg_process_after_insert", web_ref, v_proc_late1
    yield ma(
        "late_tg_process_clears_fsm",
        "process_add_configs",
        '        if _p10_is_comp(_p10_prod):\n'
        '            await message.answer("⛔️ این محصول composite است و افزودن لینک بانکی برای آن مجاز نیست.")\n'
        '            return',
        '        if _p10_is_comp(_p10_prod):\n'
        '            await state.clear()\n'
        '            await message.answer("⛔️ این محصول composite است و افزودن لینک بانکی برای آن مجاز نیست.")\n'
        '            return',
    )
    v_over_tg = edit_fn(admin_ref, "cb_pick_product_for_configs", "if _p10_is_comp(_p10_prod):", "if _p10_prod is not None:")
    v_over_tg = edit_fn(v_over_tg, "process_add_configs", "if _p10_is_comp(_p10_prod):", "if _p10_prod is not None:")
    yield "overstrict_tg_stock_add_legacy", web_ref, v_over_tg

    # 3. Non-owner pending-order review & owner exception (19)
    yield ma("omit_pending_orders_staff_filter", "cb_admin_pending_orders", TG_QUEUE_FILTER, "")
    yield ma(
        "omit_pending_orders_diagnostic",
        "cb_admin_pending_orders",
        '                logger.warning("composite_unsupported: omitted composite pending orders for non-owner staff")\n',
        "                pass\n",
    )
    yield ma(
        "overstrict_pending_orders_hide_owner",
        "cb_admin_pending_orders",
        "if not _p10_can_review_composite(call.from_user.id):",
        "if True:",
    )
    yield ma(
        "allow_reseller_owner_pending_orders",
        "cb_admin_pending_orders",
        "if not _p10_can_review_composite(call.from_user.id):",
        "if not owner_only(call.from_user.id):",
    )
    yield ma("omit_view_order_staff_guard", "cb_view_order", TG_VIEW_GUARD, "")
    yield ma(
        "view_order_staff_no_reason",
        "cb_view_order",
        'await call.answer("⛔️ بررسی سفارش composite فقط برای مالک اصلی مجاز است.", show_alert=True)',
        'await call.answer("⛔️ دسترسی کافی نیست.", show_alert=True)',
    )
    v_view_late1 = edit_fn(admin_ref, "cb_view_order", TG_VIEW_GUARD, "")
    v_view_late1 = edit_fn(
        v_view_late1,
        "cb_view_order",
        "                caption, kb.order_review_kb(order_id)\n            )\n",
        "                caption, kb.order_review_kb(order_id)\n            )\n"
        '            if not _p10_can_review_composite(call.from_user.id) and _p10_order_is_comp(order):\n'
        '                await call.answer("⛔️ بررسی سفارش composite فقط برای مالک اصلی مجاز است.", show_alert=True)\n'
        "                return\n",
    )
    yield "late_view_order_after_receipt", web_ref, v_view_late1
    v_view_late2 = edit_fn(admin_ref, "cb_view_order", TG_VIEW_GUARD, "")
    v_view_late2 = edit_fn(
        v_view_late2,
        "cb_view_order",
        "            await call.message.answer(caption, reply_markup=kb.order_review_kb(order_id))\n",
        "            await call.message.answer(caption, reply_markup=kb.order_review_kb(order_id))\n"
        '            if not _p10_can_review_composite(call.from_user.id) and _p10_order_is_comp(order):\n'
        '                await call.answer("⛔️ بررسی سفارش composite فقط برای مالک اصلی مجاز است.", show_alert=True)\n'
        "                return\n",
    )
    yield "late_view_order_after_caption", web_ref, v_view_late2
    yield ma(
        "view_order_leaks_receipt_canary",
        "cb_view_order",
        'await call.answer("⛔️ بررسی سفارش composite فقط برای مالک اصلی مجاز است.", show_alert=True)',
        'await call.answer(f"⛔️ سفارش composite ({order[\'receipt_file_id\']})", show_alert=True)',
    )
    yield ma(
        "overstrict_view_order_block_owner",
        "cb_view_order",
        "if not _p10_can_review_composite(call.from_user.id) and _p10_order_is_comp(order):",
        "if _p10_order_is_comp(order):",
    )
    yield ma(
        "allow_reseller_owner_view_order",
        "cb_view_order",
        "if not _p10_can_review_composite(call.from_user.id) and _p10_order_is_comp(order):",
        "if not owner_only(call.from_user.id) and _p10_order_is_comp(order):",
    )
    yield ma("omit_order_ordinary_product", "_p10_order_is_comp", "if opid and _p10_is_comp(db.get_product(opid)):", "if False:")
    yield ma("omit_order_custom_ccp", "_p10_order_is_comp", "if cpid and _p10_is_comp(db.get_custom_config_product(cpid)):", "if False:")
    yield ma("omit_order_renewal_custom_origin", "_p10_custom_is_comp", 'oid = cc["order_id"] if "order_id" in cc.keys() else None', "oid = None")
    yield ma("omit_order_renewal_bank_product", "_p10_config_is_comp", "if pid and _p10_is_comp(db.get_product(pid)):", "if False:")
    yield ma(
        "order_renewal_test_plan_active_only",
        "_p10_custom_product",
        "return db.get_test_config_plan(pid)",
        '_tp = db.get_test_config_plan(pid)\n            return _tp if (_tp and _tp["is_active"]) else None',
    )
    yield ma(
        "poly_order_custom_checks_products",
        "_p10_order_is_comp",
        '            if cpid and _p10_is_comp(db.get_custom_config_product(cpid)):\n'
        '                return True\n'
        '            return False',
        '            if cpid and _p10_is_comp(db.get_custom_config_product(cpid)):\n'
        '                return True',
    )
    yield ma(
        "poly_order_test_checks_ccp",
        "_p10_custom_product",
        '        if src == "test":\n            return db.get_test_config_plan(pid)\n        return db.get_custom_config_product(pid)',
        "        return db.get_custom_config_product(pid)",
    )
    yield ma(
        "overstrict_order_premigration",
        "_p10_is_comp",
        'return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"',
        'return rec is not None and ("service_kind" not in rec.keys() or rec["service_kind"] == "composite")',
    )
