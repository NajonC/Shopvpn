"""T050-CG-P09 scratch-only executable reference and 48 independent rule-based mutants."""
from __future__ import annotations

import ast

SOURCES = ["handlers_user.py"]
PACKET = "tests/integration/test_composite_telegram_renewal_parent_guards.py"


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


HELPERS = '''    def _p9_is_comp(rec) -> bool:
        return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"

    def _p9_custom_product(cc):
        if cc is None:
            return None
        pid = cc["product_id"] if "product_id" in cc.keys() else None
        if not pid:
            return None
        src = cc["source"] if "source" in cc.keys() else "custom_config"
        if src == "test":
            return db.get_test_config_plan(pid)
        return db.get_custom_config_product(pid)

    def _p9_custom_is_comp(cc, user_tg_id: int, _seen=frozenset()) -> bool:
        if cc is None:
            return False
        if _p9_is_comp(cc):
            return True
        if _p9_is_comp(_p9_custom_product(cc)):
            return True
        oid = cc["order_id"] if "order_id" in cc.keys() else None
        if oid:
            orig = db.get_order(oid)
            if orig is not None and orig["user_id"] == user_tg_id:
                if _p9_order_is_comp(orig, user_tg_id, _seen):
                    return True
        return False

    def _p9_config_is_comp(cfg, user_tg_id: int, _seen=frozenset()) -> bool:
        if cfg is None:
            return False
        if _p9_is_comp(cfg):
            return True
        pid = cfg["product_id"] if "product_id" in cfg.keys() else None
        if pid and _p9_is_comp(db.get_product(pid)):
            return True
        oid = cfg["order_id"] if "order_id" in cfg.keys() else None
        if oid:
            orig = db.get_order(oid)
            if orig is not None and orig["user_id"] == user_tg_id:
                if _p9_order_is_comp(orig, user_tg_id, _seen):
                    return True
        cid = cfg["id"] if "id" in cfg.keys() else None
        if cid is not None:
            for orig in db.get_user_orders(user_tg_id):
                if "config_id" in orig.keys() and orig["config_id"] == cid:
                    if _p9_order_is_comp(orig, user_tg_id, _seen):
                        return True
        return False

    def _p9_target_is_comp(target_kind: str, target_id: int, user_tg_id: int, _seen=frozenset()) -> bool:
        if not target_kind or not target_id:
            return False
        prefix = "x" if target_kind == "custom" else "c"
        item = _find_my_orders_item(user_tg_id, f"{prefix}{target_id}")
        if _p9_item_is_comp(item, user_tg_id, _seen):
            return True
        if target_kind == "custom":
            cc = db.get_custom_config_by_id(target_id)
            if cc is not None and _p9_custom_is_comp(cc, user_tg_id, _seen):
                return True
        elif target_kind == "config":
            cfg = db.get_config_by_id(target_id)
            if cfg is not None and _p9_config_is_comp(cfg, user_tg_id, _seen):
                return True
        return False

    def _p9_order_is_comp(order, user_tg_id: int, _seen=frozenset()) -> bool:
        if order is None:
            return False
        if _p9_is_comp(order):
            return True
        oid = order["id"] if "id" in order.keys() else None
        if oid is not None:
            if oid in _seen:
                return False
            _seen = _seen | {oid}
        owner_uid = order["user_id"] if "user_id" in order.keys() and order["user_id"] is not None else user_tg_id
        if "is_renewal" in order.keys() and order["is_renewal"]:
            rtk = order["renewal_target_kind"] if "renewal_target_kind" in order.keys() else None
            rti = order["renewal_target_id"] if "renewal_target_id" in order.keys() else None
            if rtk and rti and _p9_target_is_comp(rtk, rti, owner_uid, _seen):
                return True
            return False
        if "is_custom_config" in order.keys() and order["is_custom_config"]:
            cpid = order["custom_product_id"] if "custom_product_id" in order.keys() else None
            if cpid and _p9_is_comp(db.get_custom_config_product(cpid)):
                return True
            return False
        opid = order["product_id"] if "product_id" in order.keys() else None
        if opid and _p9_is_comp(db.get_product(opid)):
            return True
        return False

    def _p9_item_is_comp(item, user_tg_id: int, _seen=frozenset()) -> bool:
        if not item:
            return False
        if _p9_custom_is_comp(item.get("custom"), user_tg_id, _seen):
            return True
        if _p9_config_is_comp(item.get("config"), user_tg_id, _seen):
            return True
        if _p9_order_is_comp(item.get("order"), user_tg_id, _seen):
            return True
        return False

'''

RAISE_CB_CALL = (
    "        if _p9_item_is_comp(item, call.from_user.id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_CB_UID = (
    "        if _p9_item_is_comp(item, user_tg_id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_PICK_PROD = (
    "        if _p9_is_comp(product):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_PROCESS = (
    "        if _p9_item_is_comp(_find_my_orders_item(user_tg_id, cb_id), user_tg_id) or _p9_target_is_comp(target_kind, target_id, user_tg_id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_CARD2CARD = (
    "        if order['renewal_mode'] != 'full' and _p9_order_is_comp(order, call.from_user.id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_ORDER_CALL = (
    "        if _p9_order_is_comp(order, call.from_user.id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_ORDER_MSG = (
    "        if _p9_order_is_comp(order, message.from_user.id):\n"
    "            raise ValueError('composite_unsupported')\n"
)


def build_reference(src: str) -> str:
    src = once(src, "    def _find_my_orders_item(", HELPERS + "    def _find_my_orders_item(")

    # cb_service_toggle (L3207) — included only so full dependent file T050kd-ke passes alongside P9
    src = edit_fn(
        src,
        "cb_service_toggle",
        '        if not item or item["kind"] != "custom":',
        RAISE_CB_UID + '        if not item or item["kind"] != "custom":',
    )

    # _process_renewal_order (L3463)
    src = edit_fn(
        src,
        "_process_renewal_order",
        "        wallet_credit = (await asyncio.to_thread(db.get_wallet_credit, user_tg_id))",
        RAISE_PROCESS + "        wallet_credit = (await asyncio.to_thread(db.get_wallet_credit, user_tg_id))",
    )

    # cb_service_renew_start (L3545)
    src = edit_fn(
        src,
        "cb_service_renew_start",
        '        if not item or item["kind"] not in ("config", "custom"):',
        RAISE_CB_CALL + '        if not item or item["kind"] not in ("config", "custom"):',
    )
    src = edit_fn(
        src,
        "cb_service_renew_start",
        '            all_products = [p for p in (await asyncio.to_thread(db.get_all_products)) if p["is_auto_provision"] and p["is_active"]]',
        '            all_products = [p for p in (await asyncio.to_thread(db.get_all_products)) if p["is_auto_provision"] and p["is_active"] and not _p9_is_comp(p)]',
    )

    # cb_service_renew_pick (L3648)
    src = edit_fn(
        src,
        "cb_service_renew_pick",
        '        if not item or item["kind"] not in ("config", "custom"):',
        RAISE_CB_UID + '        if not item or item["kind"] not in ("config", "custom"):',
    )
    src = edit_fn(
        src,
        "cb_service_renew_pick",
        "        if not product:",
        RAISE_PICK_PROD + "        if not product:",
    )

    # cb_pay_card2card_renewal (L3704) — preserves FR-005/FR-014 manual full-renewal exception
    src = edit_fn(
        src,
        "cb_pay_card2card_renewal",
        "        await call.answer()\n",
        RAISE_CARD2CARD + "        await call.answer()\n",
    )

    # cb_pay_card_auto_renewal (L3721) & cb_pay_customgw_renewal (L3854)
    for fn in ("cb_pay_card_auto_renewal", "cb_pay_customgw_renewal"):
        src = edit_fn(
            src,
            fn,
            "        await call.answer()\n",
            RAISE_ORDER_CALL + "        await call.answer()\n",
        )

    # 4 gateway invoice callers (L3740-3851)
    for fn in (
        "cb_pay_crypto_renewal",
        "cb_pay_abangateway_renewal",
        "cb_pay_blupal_renewal",
        "cb_pay_noapay_renewal",
    ):
        src = edit_fn(
            src,
            fn,
            '        await call.answer("در حال ساخت فاکتور...")\n',
            RAISE_ORDER_CALL + '        await call.answer("در حال ساخت فاکتور...")\n',
        )

    # receive_customgw_phone_renewal (L3879)
    src = edit_fn(
        src,
        "receive_customgw_phone_renewal",
        "        await state.set_state(RenewalFlow.waiting_receipt)\n",
        RAISE_ORDER_MSG + "        await state.set_state(RenewalFlow.waiting_receipt)\n",
    )

    # receive_renewal_receipt (L3919)
    src = edit_fn(
        src,
        "receive_renewal_receipt",
        "        file_id, receipt_type = _receipt_payload(message)\n",
        RAISE_ORDER_MSG + "        file_id, receipt_type = _receipt_payload(message)\n",
    )

    return src


EXPECT = {
    # 1. Parent-record resolution & polymorphic collision mutants (15)
    "omit_bank_cfg_product": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[bank_cfg_product-time]", "DID NOT RAISE"),
        (f"{PACKET}::test_pay_card_auto_renewal_parent_composite_refused[bank_cfg_product-time]", "DID NOT RAISE"),
    ],
    "omit_bank_cfg_origin_order": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[bank_cfg_origin_order-time]", "DID NOT RAISE"),
        (f"{PACKET}::test_receive_renewal_receipt_parent_composite_refused[bank_cfg_origin_order-photo]", "DID NOT RAISE"),
    ],
    "omit_bank_reverse_order_link": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[bank_order_product-crypto]", "DID NOT RAISE"),
        (f"{PACKET}::test_receive_renewal_receipt_parent_composite_refused[bank_order_product-photo]", "DID NOT RAISE"),
    ],
    "omit_direct_target_resolution": [
        (f"{PACKET}::test_pay_card_auto_renewal_parent_composite_refused[bank_disabled_cfg_product-time]", "DID NOT RAISE"),
        (f"{PACKET}::test_receive_renewal_receipt_parent_composite_refused[bank_disabled_cfg_product-photo]", "DID NOT RAISE"),
    ],
    "omit_custom_origin_order": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[origin_order_composite-full]", "DID NOT RAISE"),
        (f"{PACKET}::test_pay_card_auto_renewal_parent_composite_refused[origin_order_composite-full]", "DID NOT RAISE"),
    ],
    "omit_custom_origin_order_product": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[origin_order_product-full]", "DID NOT RAISE"),
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_product-abangateway]", "DID NOT RAISE"),
    ],
    "omit_custom_origin_order_ccp": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[origin_order_ccp-full]", "DID NOT RAISE"),
        (f"{PACKET}::test_pay_customgw_and_phone_parent_composite_refused[resume-origin_order_ccp]", "DID NOT RAISE"),
    ],
    "omit_custom_ccp": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[ccp_parent-full]", "DID NOT RAISE"),
        (f"{PACKET}::test_receive_renewal_receipt_parent_composite_refused[ccp_parent-photo]", "DID NOT RAISE"),
    ],
    "omit_custom_test_plan": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[test_plan_active-full]", "DID NOT RAISE"),
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[test_plan_active-noapay]", "DID NOT RAISE"),
    ],
    "test_plan_active_only": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[test_plan_inactive-volume]", "DID NOT RAISE"),
        (f"{PACKET}::test_receive_renewal_receipt_parent_composite_refused[test_plan_inactive-document]", "DID NOT RAISE"),
    ],
    "poly_test_checks_ccp": [
        (f"{PACKET}::test_renewal_flow_bidirectional_numeric_id_collisions[test_vs_comp_ccp-renew_start_full]", "ValueError"),
        (f"{PACKET}::test_renewal_flow_bidirectional_numeric_id_collisions[test_vs_comp_ccp-pay_card_auto]", "ValueError"),
    ],
    "poly_custom_checks_testplan": [
        (f"{PACKET}::test_renewal_flow_bidirectional_numeric_id_collisions[custom_vs_comp_testplan-renew_start_full]", "ValueError"),
        (f"{PACKET}::test_renewal_flow_bidirectional_numeric_id_collisions[custom_vs_comp_testplan-pay_crypto]", "ValueError"),
    ],
    "poly_custom_order_checks_products": [
        (f"{PACKET}::test_renewal_flow_bidirectional_numeric_id_collisions[custom_order_vs_comp_product-pay_blupal]", "ValueError"),
    ],
    "overstrict_premigration": [
        (f"{PACKET}::test_renewal_flow_premigration_schema[renew_start_full]", "ValueError"),
        (f"{PACKET}::test_renewal_flow_premigration_schema[receive_receipt]", "ValueError"),
    ],
    "overstrict_sibling_block": [
        (f"{PACKET}::test_renewal_flow_sibling_legacy_exact[renew_start_full]", "ValueError"),
        (f"{PACKET}::test_renewal_flow_sibling_legacy_exact[pay_card_auto]", "ValueError"),
    ],
    # 2. Renewal entry & checkout callers (12)
    "omit_renew_start_guard": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[origin_order_composite-full]", "DID NOT RAISE"),
        (f"{PACKET}::test_renew_start_parent_composite_refused[bank_cfg_product-time]", "DID NOT RAISE"),
    ],
    "renew_start_after_test_check": [
        (f"{PACKET}::test_renew_start_parent_composite_refused[test_plan_active-full]", "DID NOT RAISE"),
        (f"{PACKET}::test_renew_start_parent_composite_refused[test_plan_inactive-time]", "DID NOT RAISE"),
    ],
    "omit_renew_start_full_sku_filter": [
        (f"{PACKET}::test_renew_start_full_menu_filters_real_composite_product[mixed]", "assert"),
        (f"{PACKET}::test_renew_start_full_menu_filters_real_composite_product[only_composite]", "assert"),
    ],
    "overstrict_renew_start_foreign": [
        (f"{PACKET}::test_renewal_flow_foreign_owner_opaque[renew_start_time-bank_cfg_product]", "ValueError"),
    ],
    "omit_process_renewal_order_guard": [
        (f"{PACKET}::test_process_renewal_order_direct_parent_composite_refused[origin_order_composite]", "DID NOT RAISE"),
        (f"{PACKET}::test_receive_renewal_amount_parent_composite_refused[origin_order_composite-volume-1000-both]", "DID NOT RAISE"),
    ],
    "late_process_renewal_order_after_debit": [
        (f"{PACKET}::test_process_renewal_order_direct_parent_composite_refused[bank_cfg_product]", "assert"),
        (f"{PACKET}::test_receive_renewal_amount_parent_composite_refused[bank_cfg_product-time-1000-both]", "assert"),
    ],
    "omit_process_stored_target_check": [
        (f"{PACKET}::test_receive_renewal_amount_parent_composite_refused[bank_cfg_product-time-1000-stored_only]", "DID NOT RAISE"),
        (f"{PACKET}::test_receive_renewal_amount_parent_composite_refused[test_plan_inactive-time-50000-stored_only]", "DID NOT RAISE"),
    ],
    "omit_process_cb_id_check": [
        (f"{PACKET}::test_receive_renewal_amount_parent_composite_refused[bank_cfg_product-time-1000-cb_only]", "DID NOT RAISE"),
        (f"{PACKET}::test_receive_renewal_amount_parent_composite_refused[origin_order_composite-volume-50000-cb_only]", "DID NOT RAISE"),
    ],
    "omit_renew_pick_item_guard": [
        (f"{PACKET}::test_renew_pick_parent_composite_and_sku_refused[custom_origin_order_early_disc-origin_order_composite-full-False-1000-True]", "assert"),
    ],
    "omit_renew_pick_product_guard": [
        (f"{PACKET}::test_renew_pick_parent_composite_and_sku_refused[legacy_custom_comp_sku_partial-None-full-True-1000-True]", "DID NOT RAISE"),
        (f"{PACKET}::test_renew_pick_parent_composite_and_sku_refused[legacy_bank_comp_sku_time-None-time-True-1000-False]", "DID NOT RAISE"),
    ],
    "late_renew_pick_after_discount": [
        (f"{PACKET}::test_renew_pick_parent_composite_and_sku_refused[legacy_custom_comp_sku_partial-None-full-True-1000-True]", "assert"),
    ],
    "overstrict_renew_pick_all_products": [
        (f"{PACKET}::test_renewal_flow_sibling_legacy_exact[pick_full_early_discount]", "ValueError"),
    ],
    # 3. Card payment callers & manual full-renewal exception (6)
    "omit_card2card_addon_guard": [
        (f"{PACKET}::test_pay_card2card_renewal_parent_composite_addons_refused[origin_order_composite-volume]", "DID NOT RAISE"),
        (f"{PACKET}::test_pay_card2card_renewal_parent_composite_addons_refused[bank_cfg_product-time]", "DID NOT RAISE"),
    ],
    "late_card2card_after_details": [
        (f"{PACKET}::test_pay_card2card_renewal_parent_composite_addons_refused[origin_order_composite-volume]", "assert"),
    ],
    "overstrict_manual_full_exception": [
        (f"{PACKET}::test_pay_card2card_renewal_manual_full_exception_preserved[origin_order_composite]", "ValueError"),
        (f"{PACKET}::test_pay_card2card_renewal_manual_full_exception_preserved[ccp_parent]", "ValueError"),
    ],
    "omit_card_auto_guard": [
        (f"{PACKET}::test_pay_card_auto_renewal_parent_composite_refused[origin_order_composite-full]", "DID NOT RAISE"),
    ],
    "late_card_auto_after_reservation": [
        (f"{PACKET}::test_pay_card_auto_renewal_parent_composite_refused[origin_order_composite-full]", "assert"),
    ],
    "overstrict_card_auto_legacy": [
        (f"{PACKET}::test_renewal_flow_sibling_legacy_exact[pay_card_auto]", "ValueError"),
    ],
    # 4. Automated gateway, custom gateway, phone resume, and receipt callers (15)
    "omit_crypto_guard": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_composite-crypto]", "DID NOT RAISE"),
    ],
    "late_crypto_after_invoice": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_composite-crypto]", "assert"),
    ],
    "omit_abangateway_guard": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_composite-abangateway]", "DID NOT RAISE"),
    ],
    "late_abangateway_after_invoice": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_composite-abangateway]", "assert"),
    ],
    "omit_blupal_guard": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_composite-blupal]", "DID NOT RAISE"),
    ],
    "late_blupal_after_invoice": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_composite-blupal]", "assert"),
    ],
    "omit_noapay_guard": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_composite-noapay]", "DID NOT RAISE"),
    ],
    "late_noapay_after_invoice": [
        (f"{PACKET}::test_pay_gateway_invoices_parent_composite_refused[origin_order_composite-noapay]", "assert"),
    ],
    "omit_customgw_guard": [
        (f"{PACKET}::test_pay_customgw_and_phone_parent_composite_refused[direct-origin_order_composite]", "DID NOT RAISE"),
        (f"{PACKET}::test_pay_customgw_and_phone_parent_composite_refused[prompt-origin_order_composite]", "DID NOT RAISE"),
    ],
    "late_customgw_after_prompt": [
        (f"{PACKET}::test_pay_customgw_and_phone_parent_composite_refused[prompt-origin_order_composite]", "assert"),
    ],
    "omit_phone_resume_guard": [
        (f"{PACKET}::test_pay_customgw_and_phone_parent_composite_refused[resume-origin_order_product]", "DID NOT RAISE"),
    ],
    "late_phone_resume_after_fsm": [
        (f"{PACKET}::test_pay_customgw_and_phone_parent_composite_refused[resume-origin_order_product]", "assert"),
    ],
    "omit_renewal_receipt_guard": [
        (f"{PACKET}::test_receive_renewal_receipt_parent_composite_refused[origin_order_composite-photo]", "DID NOT RAISE"),
    ],
    "late_renewal_receipt_after_persist": [
        (f"{PACKET}::test_receive_renewal_receipt_parent_composite_refused[origin_order_composite-photo]", "assert"),
    ],
    "late_renewal_receipt_after_notify": [
        (f"{PACKET}::test_receive_renewal_receipt_parent_composite_refused[origin_order_composite-photo]", "assert"),
    ],
}


def variants(src: str):
    ref = build_reference(src)
    yield "reference", ref

    def m(name: str, fn: str, old: str, new: str):
        return name, edit_fn(ref, fn, old, new)

    # 1. Parent-record resolution & polymorphic collision mutants (15)
    yield m("omit_bank_cfg_product", "_p9_config_is_comp", "if pid and _p9_is_comp(db.get_product(pid)):", "if False:")
    # Remove configs.order_id + item["order"] together so _my_orders_items's item["order"] does not mask dropping configs.order_id
    v_cfg_orig = edit_fn(ref, "_p9_item_is_comp", 'if _p9_order_is_comp(item.get("order"), user_tg_id, _seen):', "if False:")
    v_cfg_orig = edit_fn(
        v_cfg_orig,
        "_p9_config_is_comp",
        'oid = cfg["order_id"] if "order_id" in cfg.keys() else None',
        "oid = None",
    )
    yield "omit_bank_cfg_origin_order", v_cfg_orig
    # Remove reverse orders.config_id link across BOTH _p9_item_is_comp and _p9_config_is_comp so neither masks the other
    v_rev = edit_fn(ref, "_p9_item_is_comp", 'if _p9_order_is_comp(item.get("order"), user_tg_id, _seen):', "if False:")
    v_rev = edit_fn(v_rev, "_p9_config_is_comp", 'if "config_id" in orig.keys() and orig["config_id"] == cid:', "if False:")
    yield "omit_bank_reverse_order_link", v_rev
    yield m(
        "omit_direct_target_resolution",
        "_p9_target_is_comp",
        '        if target_kind == "custom":\n'
        '            cc = db.get_custom_config_by_id(target_id)\n'
        '            if cc is not None and _p9_custom_is_comp(cc, user_tg_id, _seen):\n'
        '                return True\n'
        '        elif target_kind == "config":\n'
        '            cfg = db.get_config_by_id(target_id)\n'
        '            if cfg is not None and _p9_config_is_comp(cfg, user_tg_id, _seen):\n'
        '                return True',
        "        pass",
    )
    yield m(
        "omit_custom_origin_order",
        "_p9_custom_is_comp",
        'oid = cc["order_id"] if "order_id" in cc.keys() else None',
        "oid = None",
    )
    yield m("omit_custom_origin_order_product", "_p9_order_is_comp", "if opid and _p9_is_comp(db.get_product(opid)):", "if False:")
    yield m(
        "omit_custom_origin_order_ccp",
        "_p9_order_is_comp",
        "if cpid and _p9_is_comp(db.get_custom_config_product(cpid)):",
        "if False:",
    )
    yield m("omit_custom_ccp", "_p9_custom_product", "return db.get_custom_config_product(pid)", "return None")
    yield m("omit_custom_test_plan", "_p9_custom_product", "return db.get_test_config_plan(pid)", "return None")
    yield m(
        "test_plan_active_only",
        "_p9_custom_product",
        "return db.get_test_config_plan(pid)",
        '_tp = db.get_test_config_plan(pid)\n            return _tp if (_tp and _tp["is_active"]) else None',
    )
    yield m(
        "poly_test_checks_ccp",
        "_p9_custom_product",
        '        if src == "test":\n            return db.get_test_config_plan(pid)\n        return db.get_custom_config_product(pid)',
        "        return db.get_custom_config_product(pid)",
    )
    yield m(
        "poly_custom_checks_testplan",
        "_p9_custom_product",
        '        if src == "test":\n            return db.get_test_config_plan(pid)\n        return db.get_custom_config_product(pid)',
        "        return db.get_test_config_plan(pid)",
    )
    yield m(
        "poly_custom_order_checks_products",
        "_p9_order_is_comp",
        '            if cpid and _p9_is_comp(db.get_custom_config_product(cpid)):\n'
        '                return True\n'
        '            return False',
        '            if cpid and _p9_is_comp(db.get_custom_config_product(cpid)):\n'
        '                return True',
    )
    yield m(
        "overstrict_premigration",
        "_p9_is_comp",
        'return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"',
        'return rec is not None and ("service_kind" not in rec.keys() or rec["service_kind"] == "composite")',
    )
    yield m(
        "overstrict_sibling_block",
        "_p9_item_is_comp",
        "        if not item:\n            return False",
        "        if not item:\n            return False\n"
        "        if any(_p9_custom_is_comp(c, user_tg_id, _seen) for c in db.get_custom_configs_for_user(user_tg_id)):\n"
        "            return True",
    )

    # 2. Renewal entry & checkout callers (12)
    yield m("omit_renew_start_guard", "cb_service_renew_start", RAISE_CB_CALL, "")
    yield m(
        "renew_start_after_test_check",
        "cb_service_renew_start",
        RAISE_CB_CALL
        + '        if not item or item["kind"] not in ("config", "custom"):\n'
        '            await call.answer("این مورد یافت نشد.", show_alert=True)\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await call.answer("این قابلیت برای کانفیگ تست در دسترس نیست.", show_alert=True)\n'
        '            return',
        '        if not item or item["kind"] not in ("config", "custom"):\n'
        '            await call.answer("این مورد یافت نشد.", show_alert=True)\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await call.answer("این قابلیت برای کانفیگ تست در دسترس نیست.", show_alert=True)\n'
        '            return\n'
        + RAISE_CB_CALL.rstrip("\n"),
    )
    yield m(
        "omit_renew_start_full_sku_filter",
        "cb_service_renew_start",
        'if p["is_auto_provision"] and p["is_active"] and not _p9_is_comp(p)]',
        'if p["is_auto_provision"] and p["is_active"]]',
    )
    yield m(
        "overstrict_renew_start_foreign",
        "cb_service_renew_start",
        RAISE_CB_CALL,
        '        if cb_id.startswith("c"):\n'
        '            _any_cfg = db.get_config_by_id(int(cb_id[1:]))\n'
        '            if _any_cfg is not None and _p9_config_is_comp(_any_cfg, _any_cfg["assigned_user_id"] or call.from_user.id):\n'
        "                raise ValueError('composite_unsupported')\n"
        + RAISE_CB_CALL,
    )
    yield m("omit_process_renewal_order_guard", "_process_renewal_order", RAISE_PROCESS, "")
    yield m(
        "late_process_renewal_order_after_debit",
        "_process_renewal_order",
        RAISE_PROCESS
        + "        wallet_credit = (await asyncio.to_thread(db.get_wallet_credit, user_tg_id))\n"
        "        wallet_used = min(wallet_credit, price)\n"
        "        if wallet_used > 0:\n"
        "            (await asyncio.to_thread(db.add_wallet_credit, user_tg_id, -wallet_used))",
        "        wallet_credit = (await asyncio.to_thread(db.get_wallet_credit, user_tg_id))\n"
        "        wallet_used = min(wallet_credit, price)\n"
        "        if wallet_used > 0:\n"
        "            (await asyncio.to_thread(db.add_wallet_credit, user_tg_id, -wallet_used))\n"
        + RAISE_PROCESS.rstrip("\n"),
    )
    yield m(
        "omit_process_stored_target_check",
        "_process_renewal_order",
        "if _p9_item_is_comp(_find_my_orders_item(user_tg_id, cb_id), user_tg_id) or _p9_target_is_comp(target_kind, target_id, user_tg_id):",
        "if _p9_item_is_comp(_find_my_orders_item(user_tg_id, cb_id), user_tg_id):",
    )
    yield m(
        "omit_process_cb_id_check",
        "_process_renewal_order",
        "if _p9_item_is_comp(_find_my_orders_item(user_tg_id, cb_id), user_tg_id) or _p9_target_is_comp(target_kind, target_id, user_tg_id):",
        "if _p9_target_is_comp(target_kind, target_id, user_tg_id):",
    )
    yield m("omit_renew_pick_item_guard", "cb_service_renew_pick", RAISE_CB_UID, "")
    yield m("omit_renew_pick_product_guard", "cb_service_renew_pick", RAISE_PICK_PROD, "")
    v_late_pick = edit_fn(ref, "cb_service_renew_pick", RAISE_PICK_PROD, "")
    v_late_pick = edit_fn(
        v_late_pick,
        "cb_service_renew_pick",
        "        await call.answer()\n",
        "        await call.answer()\n" + RAISE_PICK_PROD,
    )
    yield "late_renew_pick_after_discount", v_late_pick
    yield m("overstrict_renew_pick_all_products", "cb_service_renew_pick", "if _p9_is_comp(product):", "if product:")

    # 3. Card payment callers & manual full-renewal exception (6)
    yield m("omit_card2card_addon_guard", "cb_pay_card2card_renewal", RAISE_CARD2CARD, "")
    v_late_c2c = edit_fn(ref, "cb_pay_card2card_renewal", RAISE_CARD2CARD, "")
    v_late_c2c = edit_fn(
        v_late_c2c,
        "cb_pay_card2card_renewal",
        '        await _send_card2card_details(call.message, intro_lines, order["final_price"])',
        '        await _send_card2card_details(call.message, intro_lines, order["final_price"])\n'
        + RAISE_CARD2CARD.rstrip("\n"),
    )
    yield "late_card2card_after_details", v_late_c2c
    yield m("overstrict_manual_full_exception", "cb_pay_card2card_renewal", "order['renewal_mode'] != 'full' and ", "")
    yield m("omit_card_auto_guard", "cb_pay_card_auto_renewal", RAISE_ORDER_CALL, "")
    v_late_auto = edit_fn(ref, "cb_pay_card_auto_renewal", RAISE_ORDER_CALL, "")
    v_late_auto = edit_fn(
        v_late_auto,
        "cb_pay_card_auto_renewal",
        '            call.message, intro_lines, "order", order_id, call.from_user.id, order["final_price"],\n        )',
        '            call.message, intro_lines, "order", order_id, call.from_user.id, order["final_price"],\n        )\n'
        + RAISE_ORDER_CALL.rstrip("\n"),
    )
    yield "late_card_auto_after_reservation", v_late_auto
    yield m("overstrict_card_auto_legacy", "cb_pay_card_auto_renewal", "if _p9_order_is_comp(order, call.from_user.id):", "if order:")

    # 4. Automated gateway, custom gateway, phone resume, and receipt callers (15)
    for entry, fn, inv_line in (
        ("crypto", "cb_pay_crypto_renewal", '                order_name=f"تمدید سرویس #{order_id}",\n            )'),
        ("abangateway", "cb_pay_abangateway_renewal", '                order_name=f"تمدید سرویس #{order_id}",\n            )'),
        ("blupal", "cb_pay_blupal_renewal", '                order_name=f"تمدید سرویس #{order_id}",\n            )'),
        ("noapay", "cb_pay_noapay_renewal", '                order_name=f"تمدید سرویس #{order_id}",\n            )'),
    ):
        yield m(f"omit_{entry}_guard", fn, RAISE_ORDER_CALL, "")
        v_late = edit_fn(ref, fn, RAISE_ORDER_CALL, "")
        v_late = edit_fn(
            v_late,
            fn,
            inv_line,
            inv_line + "\n            if _p9_order_is_comp(order, call.from_user.id):\n                raise ValueError('composite_unsupported')",
        )
        yield f"late_{entry}_after_invoice", v_late

    yield m("omit_customgw_guard", "cb_pay_customgw_renewal", RAISE_ORDER_CALL, "")
    v_late_cgw = edit_fn(ref, "cb_pay_customgw_renewal", RAISE_ORDER_CALL, "")
    v_late_cgw = edit_fn(
        v_late_cgw,
        "cb_pay_customgw_renewal",
        '        if await _start_customgw_payment(\n'
        '            call.message, state, RenewalFlow.waiting_customgw_phone, gw_row,\n'
        '            prompt_prefix="⏳ در حال آماده‌سازی فاکتور...",\n'
        '        ):\n'
        '            return',
        '        if await _start_customgw_payment(\n'
        '            call.message, state, RenewalFlow.waiting_customgw_phone, gw_row,\n'
        '            prompt_prefix="⏳ در حال آماده‌سازی فاکتور...",\n'
        '        ):\n'
        "            if _p9_order_is_comp(order, call.from_user.id):\n"
        "                raise ValueError('composite_unsupported')\n"
        '            return\n'
        + RAISE_ORDER_CALL.rstrip("\n"),
    )
    yield "late_customgw_after_prompt", v_late_cgw

    yield m("omit_phone_resume_guard", "receive_customgw_phone_renewal", RAISE_ORDER_MSG, "")
    v_late_phone = edit_fn(ref, "receive_customgw_phone_renewal", RAISE_ORDER_MSG, "")
    v_late_phone = edit_fn(
        v_late_phone,
        "receive_customgw_phone_renewal",
        '            customer_phone=message.contact.phone_number, noun="سرویس", verb="تمدید می‌شود",\n        )',
        '            customer_phone=message.contact.phone_number, noun="سرویس", verb="تمدید می‌شود",\n        )\n'
        + RAISE_ORDER_MSG.rstrip("\n"),
    )
    yield "late_phone_resume_after_fsm", v_late_phone

    yield m("omit_renewal_receipt_guard", "receive_renewal_receipt", RAISE_ORDER_MSG, "")
    v_late_rcpt1 = edit_fn(ref, "receive_renewal_receipt", RAISE_ORDER_MSG, "")
    v_late_rcpt1 = edit_fn(
        v_late_rcpt1,
        "receive_renewal_receipt",
        "        (await asyncio.to_thread(db.set_order_receipt, order_id, file_id, receipt_type))",
        "        (await asyncio.to_thread(db.set_order_receipt, order_id, file_id, receipt_type))\n"
        + RAISE_ORDER_MSG.rstrip("\n"),
    )
    yield "late_renewal_receipt_after_persist", v_late_rcpt1

    v_late_rcpt2 = edit_fn(ref, "receive_renewal_receipt", RAISE_ORDER_MSG, "")
    v_late_rcpt2 = edit_fn(
        v_late_rcpt2,
        "receive_renewal_receipt",
        "        await _notify_admins_of_order(bot, order_id, receipt_file_id=file_id, receipt_type=receipt_type)",
        "        await _notify_admins_of_order(bot, order_id, receipt_file_id=file_id, receipt_type=receipt_type)\n"
        + RAISE_ORDER_MSG.rstrip("\n"),
    )
    yield "late_renewal_receipt_after_notify", v_late_rcpt2
