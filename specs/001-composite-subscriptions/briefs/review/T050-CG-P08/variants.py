"""T050-CG-P08 scratch-only executable reference and 51 independent rule-based mutants."""
from __future__ import annotations

import ast

SOURCES = ["handlers_user.py"]
PACKET = "tests/integration/test_composite_telegram_service_and_ai_parent_guards.py"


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


HELPERS = '''    def _p8_is_comp(rec) -> bool:
        return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"

    def _p8_custom_product(cc):
        if cc is None:
            return None
        pid = cc["product_id"] if "product_id" in cc.keys() else None
        if not pid:
            return None
        src = cc["source"] if "source" in cc.keys() else "custom_config"
        if src == "test":
            return db.get_test_config_plan(pid)
        return db.get_custom_config_product(pid)

    def _p8_custom_is_comp(cc, user_tg_id: int, _seen=None) -> bool:
        if cc is None:
            return False
        if _p8_is_comp(cc):
            return True
        if _p8_is_comp(_p8_custom_product(cc)):
            return True
        oid = cc["order_id"] if "order_id" in cc.keys() else None
        if oid:
            orig = db.get_order(oid)
            if orig is not None and orig["user_id"] == user_tg_id:
                if _p8_order_is_comp(orig, user_tg_id, _seen):
                    return True
        return False

    def _p8_config_is_comp(cfg, user_tg_id: int, _seen=None) -> bool:
        if cfg is None:
            return False
        if _p8_is_comp(cfg):
            return True
        pid = cfg["product_id"] if "product_id" in cfg.keys() else None
        if pid and _p8_is_comp(db.get_product(pid)):
            return True
        oid = cfg["order_id"] if "order_id" in cfg.keys() else None
        if oid:
            orig = db.get_order(oid)
            if orig is not None and orig["user_id"] == user_tg_id:
                if _p8_order_is_comp(orig, user_tg_id, _seen):
                    return True
        return False

    def _p8_order_is_comp(order, user_tg_id: int, _seen=None) -> bool:
        if order is None:
            return False
        if _seen is None:
            _seen = set()
        oid = order["id"] if "id" in order.keys() else None
        if oid is not None:
            if oid in _seen:
                return False
            _seen.add(oid)
        if _p8_is_comp(order):
            return True
        if "is_custom_config" in order.keys() and order["is_custom_config"]:
            cpid = order["custom_product_id"] if "custom_product_id" in order.keys() else None
            if cpid and _p8_is_comp(db.get_custom_config_product(cpid)):
                return True
            return False
        opid = order["product_id"] if "product_id" in order.keys() else None
        if opid and _p8_is_comp(db.get_product(opid)):
            return True
        return False

    def _p8_item_is_comp(item, user_tg_id: int) -> bool:
        if not item:
            return False
        if _p8_custom_is_comp(item.get("custom"), user_tg_id):
            return True
        if _p8_config_is_comp(item.get("config"), user_tg_id):
            return True
        if _p8_order_is_comp(item.get("order"), user_tg_id):
            return True
        return False

    def _p8_direct_delete_is_comp(user_tg_id: int, cb_id: str) -> bool:
        item = _find_my_orders_item(user_tg_id, cb_id)
        if _p8_item_is_comp(item, user_tg_id):
            return True
        if not cb_id or len(cb_id) < 2:
            return False
        kind_c, raw_id = cb_id[0], cb_id[1:]
        try:
            item_id = int(raw_id)
        except ValueError:
            return False
        if kind_c == "c":
            cfg = db.get_config_by_id(item_id)
            if cfg is not None and cfg["assigned_user_id"] == user_tg_id:
                if _p8_config_is_comp(cfg, user_tg_id):
                    return True
                for o in db.get_user_orders(user_tg_id):
                    if o["config_id"] == item_id and _p8_order_is_comp(o, user_tg_id):
                        return True
        elif kind_c == "x":
            cc = db.get_custom_config_owned(item_id, user_tg_id)
            if cc is not None and _p8_custom_is_comp(cc, user_tg_id):
                return True
        return False

'''

LIST_FILTER = "        items = [it for it in items if not _p8_item_is_comp(it, user_tg_id)]\n"

RAISE_CB_CALL = (
    "        if _p8_item_is_comp(item, call.from_user.id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_CB_UID = (
    "        if _p8_item_is_comp(item, user_tg_id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_DEL_DIRECT = (
    "        if _p8_direct_delete_is_comp(user_tg_id, cb_id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_AI = (
    "        if _p8_item_is_comp(item, user_id):\n"
    "            raise ValueError('composite_unsupported')\n"
)
RAISE_AI_SKU = (
    "            if _p8_is_comp(product):\n"
    "                raise ValueError('composite_unsupported')\n"
)

ALERT_CB_CALL = (
    "        if _p8_item_is_comp(item, call.from_user.id):\n"
    "            await call.answer('این قابلیت برای سرویس composite در دسترس نیست.', show_alert=True)\n"
    "            return\n"
)
ALERT_CB_UID = (
    "        if _p8_item_is_comp(item, user_tg_id):\n"
    "            await call.answer('این قابلیت برای سرویس composite در دسترس نیست.', show_alert=True)\n"
    "            return\n"
)
MSG_UID = (
    "        if _p8_item_is_comp(item, user_tg_id):\n"
    "            await message.answer('⛔️ این قابلیت برای سرویس composite در دسترس نیست.')\n"
    "            return\n"
)


def build_reference(src: str) -> str:
    src = once(src, "    def _find_my_orders_item(", HELPERS + "    def _find_my_orders_item(")
    src = edit_fn(src, "_show_my_orders_list", "        if not items:", LIST_FILTER + "        if not items:")

    for fn in (
        "cb_my_orders_view",
        "cb_my_orders_refresh",
        "cb_service_inquiry",
        "cb_my_orders_links",
        "cb_service_qr",
        "cb_service_history",
        "cb_my_orders_delete_ask",
        "cb_service_cut_ask",
    ):
        src = edit_fn(src, fn, "        if not item", RAISE_CB_CALL + "        if not item")

    for fn in ("cb_service_cut_confirm", "cb_service_toggle"):
        src = edit_fn(src, fn, "        if not item", RAISE_CB_UID + "        if not item")

    src = edit_fn(
        src,
        "cb_my_orders_delete_confirm",
        "        kind = cb_id[0]",
        RAISE_DEL_DIRECT + "        kind = cb_id[0]",
    )

    for fn in ("cb_service_rename_ask", "cb_service_transfer_ask"):
        src = edit_fn(src, fn, "        if not item", ALERT_CB_CALL + "        if not item")

    for fn in ("cb_service_autorenew_toggle", "cb_service_transfer_confirm"):
        src = edit_fn(src, fn, "        if not item", ALERT_CB_UID + "        if not item")

    for fn in ("service_rename_receive", "service_transfer_receive"):
        src = edit_fn(src, fn, "        if not item", MSG_UID + "        if not item")

    for fn in (
        "_ai_finalize_wallet_renewal",
        "_ai_toggle_auto_renew",
        "_ai_send_service_qr",
        "_ai_send_individual_configs",
        "_ai_toggle_service_enabled",
        "_ai_rename_service",
        "_ai_regenerate_service_access",
        "_ai_transfer_service",
        "_ai_delete_service",
    ):
        src = edit_fn(src, fn, "        if not item", RAISE_AI + "        if not item")

    src = edit_fn(
        src,
        "_ai_finalize_wallet_renewal",
        '            add_volume = product["auto_provision_volume_gb"] or 0',
        RAISE_AI_SKU + '            add_volume = product["auto_provision_volume_gb"] or 0',
    )
    return src


EXPECT = {
    # 1. Parent resolution & polymorphic collision mutants (14)
    "omit_bank_cfg_product": [
        (f"{PACKET}::test_service_list_filters_parent_composite_items[account-bank_cfg_product]", "assert"),
    ],
    "omit_bank_order_product": [
        (f"{PACKET}::test_service_reads_bank_and_pending_parent_composite_refused[view-bank_order_product]", "DID NOT RAISE"),
    ],
    "omit_bank_cfg_origin_order": [
        (f"{PACKET}::test_service_reads_bank_and_pending_parent_composite_refused[view-bank_cfg_origin_order]", "DID NOT RAISE"),
    ],
    "omit_custom_origin_order": [
        (f"{PACKET}::test_service_reads_custom_parent_composite_refused[view-origin_order_composite]", "DID NOT RAISE"),
    ],
    "omit_custom_ccp": [
        (f"{PACKET}::test_service_reads_custom_parent_composite_refused[view-ccp_parent]", "DID NOT RAISE"),
    ],
    "omit_custom_test_plan": [
        (f"{PACKET}::test_service_list_filters_parent_composite_items[account-test_plan_active]", "assert"),
    ],
    "test_plan_active_only": [
        (f"{PACKET}::test_service_reads_custom_parent_composite_refused[view-test_plan_inactive]", "DID NOT RAISE"),
    ],
    "omit_pending_ordinary_product": [
        (f"{PACKET}::test_service_reads_bank_and_pending_parent_composite_refused[view-pending_ordinary_product]", "DID NOT RAISE"),
    ],
    "omit_pending_custom_ccp": [
        (f"{PACKET}::test_service_reads_bank_and_pending_parent_composite_refused[view-pending_custom_ccp]", "DID NOT RAISE"),
    ],
    "poly_test_checks_ccp": [
        (f"{PACKET}::test_service_list_controls_collisions_isolation_premigration[collision_test_vs_comp_ccp_and_product]", "assert"),
        (f"{PACKET}::test_service_and_ai_bidirectional_numeric_id_collisions[test_vs_comp-cut_ask]", "ValueError"),
    ],
    "poly_custom_checks_testplan": [
        (f"{PACKET}::test_service_list_controls_collisions_isolation_premigration[collision_custom_vs_comp_testplan_and_product]", "assert"),
        (f"{PACKET}::test_service_and_ai_bidirectional_numeric_id_collisions[custom_vs_comp-autorenew]", "assert"),
    ],
    "poly_custom_order_checks_products": [
        (f"{PACKET}::test_service_list_controls_collisions_isolation_premigration[collision_pending_custom_vs_comp_product]", "assert"),
    ],
    "overstrict_premigration": [
        (f"{PACKET}::test_service_list_controls_collisions_isolation_premigration[premigration_list]", "assert"),
        (f"{PACKET}::test_service_and_ai_premigration_schema[ai_dispatch]", "ValueError"),
    ],
    "overstrict_sibling_block": [
        (f"{PACKET}::test_service_actions_sibling_legacy_exact[view]", "ValueError"),
        (f"{PACKET}::test_ai_dispatch_sibling_legacy_exact[send_service_qr]", "ValueError"),
    ],
    # 2. List & read handler mutants (9)
    "omit_list_filter": [
        (f"{PACKET}::test_service_list_filters_parent_composite_items[account-bank_cfg_product]", "assert"),
        (f"{PACKET}::test_service_list_filters_parent_composite_items[back-origin_order_composite]", "assert"),
    ],
    "omit_view": [
        (f"{PACKET}::test_service_reads_custom_parent_composite_refused[view-origin_order_composite]", "DID NOT RAISE"),
    ],
    "omit_refresh": [
        (f"{PACKET}::test_service_reads_custom_parent_composite_refused[refresh-origin_order_composite]", "DID NOT RAISE"),
    ],
    "omit_inquiry": [
        (f"{PACKET}::test_service_reads_custom_parent_composite_refused[inquiry-origin_order_composite]", "DID NOT RAISE"),
    ],
    "omit_links": [
        (f"{PACKET}::test_service_reads_bank_and_pending_parent_composite_refused[links-bank_cfg_product]", "DID NOT RAISE"),
    ],
    "omit_qr": [
        (f"{PACKET}::test_service_reads_bank_and_pending_parent_composite_refused[qr-bank_cfg_product]", "DID NOT RAISE"),
    ],
    "omit_history": [
        (f"{PACKET}::test_service_reads_custom_parent_composite_refused[history-origin_order_composite]", "DID NOT RAISE"),
    ],
    "history_read_before_refusal": [
        (f"{PACKET}::test_service_reads_custom_parent_composite_refused[history-origin_order_composite]", "assert"),
    ],
    "overstrict_foreign_view": [
        (f"{PACKET}::test_service_and_ai_foreign_owner_opaque[bank-view]", "ValueError"),
    ],
    # 3. Destruction & toggle handler mutants (9)
    "omit_delete_ask": [
        (f"{PACKET}::test_service_destruction_bank_parent_composite_refused[delete_ask-bank_cfg_product]", "DID NOT RAISE"),
    ],
    "omit_delete_confirm": [
        (f"{PACKET}::test_service_destruction_bank_parent_composite_refused[delete_confirm-bank_cfg_product]", "DID NOT RAISE"),
    ],
    "omit_delete_confirm_direct_bank": [
        (f"{PACKET}::test_service_destruction_bank_parent_composite_refused[delete_confirm-bank_disabled_hidden_cfg_product]", "DID NOT RAISE"),
    ],
    "delete_confirm_foreign_disclosure": [
        (f"{PACKET}::test_service_and_ai_foreign_owner_opaque[bank-delete_confirm]", "ValueError"),
    ],
    "omit_cut_ask": [
        (f"{PACKET}::test_service_destruction_and_toggle_custom_parent_composite_refused[cut_ask-origin_order_composite]", "DID NOT RAISE"),
    ],
    "omit_cut_confirm": [
        (f"{PACKET}::test_service_destruction_and_toggle_custom_parent_composite_refused[cut_confirm-origin_order_composite]", "DID NOT RAISE"),
    ],
    "omit_toggle": [
        (f"{PACKET}::test_service_destruction_and_toggle_custom_parent_composite_refused[toggle-origin_order_composite]", "DID NOT RAISE"),
    ],
    "cut_ask_after_test_check": [
        (f"{PACKET}::test_service_destruction_and_toggle_custom_parent_composite_refused[cut_ask-test_plan_inactive]", "DID NOT RAISE"),
    ],
    "toggle_after_test_check": [
        (f"{PACKET}::test_service_destruction_and_toggle_custom_parent_composite_refused[toggle-test_plan_inactive]", "DID NOT RAISE"),
    ],
    # 4. T050w-ab handler mutants (8)
    "omit_autorenew": [
        (f"{PACKET}::test_service_w_to_ab_parent_composite_refused[autorenew-origin_order_composite]", "assert"),
    ],
    "omit_rename_ask": [
        (f"{PACKET}::test_service_w_to_ab_parent_composite_refused[rename_ask-origin_order_composite]", "assert"),
    ],
    "omit_rename_receive": [
        (f"{PACKET}::test_service_w_to_ab_parent_composite_refused[rename_receive-origin_order_composite]", "assert"),
    ],
    "omit_transfer_ask": [
        (f"{PACKET}::test_service_w_to_ab_parent_composite_refused[transfer_ask-origin_order_composite]", "assert"),
    ],
    "omit_transfer_receive": [
        (f"{PACKET}::test_service_w_to_ab_parent_composite_refused[transfer_receive-origin_order_composite]", "assert"),
    ],
    "omit_transfer_confirm": [
        (f"{PACKET}::test_service_w_to_ab_parent_composite_refused[transfer_confirm-origin_order_composite]", "assert"),
    ],
    "autorenew_after_test_check": [
        (f"{PACKET}::test_service_w_to_ab_parent_composite_refused[autorenew-test_plan_inactive]", "assert"),
    ],
    "transfer_confirm_wrong_reason": [
        (f"{PACKET}::test_service_w_to_ab_parent_composite_refused[transfer_confirm-origin_order_composite]", "assert"),
    ],
    # 5. AI-dispatch handler mutants (11)
    "omit_ai_renew_target": [
        (f"{PACKET}::test_ai_dispatch_bank_parent_composite_refused[finalize_wallet_renewal-bank_cfg_product]", "DID NOT RAISE"),
        (f"{PACKET}::test_ai_dispatch_custom_parent_composite_refused[finalize_wallet_renewal-origin_order_composite-None]", "DID NOT RAISE"),
    ],
    "omit_ai_renew_sku": [
        (f"{PACKET}::test_ai_dispatch_custom_parent_composite_refused[finalize_wallet_renewal-legacy_target_comp_sku-full]", "DID NOT RAISE"),
    ],
    "ai_renew_after_test_check": [
        (f"{PACKET}::test_ai_dispatch_custom_parent_composite_refused[finalize_wallet_renewal-test_plan_inactive-None]", "DID NOT RAISE"),
    ],
    "omit_ai_toggle_autorenew": [
        (f"{PACKET}::test_ai_dispatch_custom_parent_composite_refused[toggle_auto_renew-origin_order_composite-None]", "DID NOT RAISE"),
    ],
    "omit_ai_toggle_enabled": [
        (f"{PACKET}::test_ai_dispatch_custom_parent_composite_refused[toggle_service_enabled-origin_order_composite-None]", "DID NOT RAISE"),
    ],
    "omit_ai_rename": [
        (f"{PACKET}::test_ai_dispatch_custom_parent_composite_refused[rename_service-origin_order_composite-None]", "DID NOT RAISE"),
    ],
    "omit_ai_qr": [
        (f"{PACKET}::test_ai_dispatch_bank_parent_composite_refused[send_service_qr-bank_cfg_product]", "DID NOT RAISE"),
    ],
    "omit_ai_links": [
        (f"{PACKET}::test_ai_dispatch_bank_parent_composite_refused[send_individual_configs-bank_cfg_product]", "DID NOT RAISE"),
    ],
    "omit_ai_regen": [
        (f"{PACKET}::test_ai_dispatch_custom_parent_composite_refused[regenerate_service_access-origin_order_composite-None]", "DID NOT RAISE"),
    ],
    "omit_ai_transfer": [
        (f"{PACKET}::test_ai_dispatch_custom_parent_composite_refused[transfer_service-origin_order_composite-None]", "DID NOT RAISE"),
    ],
    "omit_ai_delete": [
        (f"{PACKET}::test_ai_dispatch_bank_parent_composite_refused[delete_service-bank_cfg_product]", "DID NOT RAISE"),
    ],
}


def variants(src: str):
    ref = build_reference(src)
    yield "reference", ref

    def m(name: str, fn: str, old: str, new: str):
        return name, edit_fn(ref, fn, old, new)

    # 1. Parent resolution & polymorphic collision mutants (14)
    yield m("omit_bank_cfg_product", "_p8_config_is_comp", "if pid and _p8_is_comp(db.get_product(pid)):", "if False:")
    yield m("omit_bank_order_product", "_p8_item_is_comp", 'if _p8_order_is_comp(item.get("order"), user_tg_id):', "if False:")
    yield m("omit_bank_cfg_origin_order", "_p8_config_is_comp", 'oid = cfg["order_id"] if "order_id" in cfg.keys() else None', "oid = None")
    yield m("omit_custom_origin_order", "_p8_custom_is_comp", 'oid = cc["order_id"] if "order_id" in cc.keys() else None', "oid = None")
    yield m("omit_custom_ccp", "_p8_custom_product", "return db.get_custom_config_product(pid)", "return None")
    yield m("omit_custom_test_plan", "_p8_custom_product", "return db.get_test_config_plan(pid)", "return None")
    yield m(
        "test_plan_active_only",
        "_p8_custom_product",
        "return db.get_test_config_plan(pid)",
        '_tp = db.get_test_config_plan(pid)\n            return _tp if (_tp and _tp["is_active"]) else None',
    )
    yield m("omit_pending_ordinary_product", "_p8_order_is_comp", "if opid and _p8_is_comp(db.get_product(opid)):", "if False:")
    yield m("omit_pending_custom_ccp", "_p8_order_is_comp", "if cpid and _p8_is_comp(db.get_custom_config_product(cpid)):", "if False:")
    yield m(
        "poly_test_checks_ccp",
        "_p8_custom_product",
        '        if src == "test":\n            return db.get_test_config_plan(pid)\n        return db.get_custom_config_product(pid)',
        '        return db.get_custom_config_product(pid)',
    )
    yield m(
        "poly_custom_checks_testplan",
        "_p8_custom_product",
        '        if src == "test":\n            return db.get_test_config_plan(pid)\n        return db.get_custom_config_product(pid)',
        '        return db.get_test_config_plan(pid)',
    )
    yield m(
        "poly_custom_order_checks_products",
        "_p8_order_is_comp",
        '            if cpid and _p8_is_comp(db.get_custom_config_product(cpid)):\n'
        '                return True\n'
        '            return False',
        '            if cpid and _p8_is_comp(db.get_custom_config_product(cpid)):\n'
        '                return True',
    )
    yield m(
        "overstrict_premigration",
        "_p8_is_comp",
        'return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"',
        'return rec is not None and ("service_kind" not in rec.keys() or rec["service_kind"] == "composite")',
    )
    yield m(
        "overstrict_sibling_block",
        "_p8_item_is_comp",
        "        if not item:\n            return False",
        "        if not item:\n            return False\n"
        "        if any(_p8_custom_is_comp(c, user_tg_id) for c in db.get_custom_configs_for_user(user_tg_id)):\n"
        "            return True",
    )

    # 2. List & read handler mutants (9)
    yield m("omit_list_filter", "_show_my_orders_list", LIST_FILTER, "")
    yield m("omit_view", "cb_my_orders_view", RAISE_CB_CALL, "")
    yield m("omit_refresh", "cb_my_orders_refresh", RAISE_CB_CALL, "")
    yield m("omit_inquiry", "cb_service_inquiry", RAISE_CB_CALL, "")
    yield m("omit_links", "cb_my_orders_links", RAISE_CB_CALL, "")
    yield m("omit_qr", "cb_service_qr", RAISE_CB_CALL, "")
    yield m("omit_history", "cb_service_history", RAISE_CB_CALL, "")
    yield m(
        "history_read_before_refusal",
        "cb_service_history",
        RAISE_CB_CALL,
        '        if item and item["kind"] == "custom":\n'
        '            await asyncio.to_thread(db.get_custom_config_history, item["custom"]["id"])\n'
        + RAISE_CB_CALL,
    )
    yield m(
        "overstrict_foreign_view",
        "cb_my_orders_view",
        RAISE_CB_CALL,
        '        if cb_id.startswith("c"):\n'
        '            _any_cfg = db.get_config_by_id(int(cb_id[1:]))\n'
        '            if _any_cfg is not None and _p8_config_is_comp(_any_cfg, _any_cfg["assigned_user_id"] or call.from_user.id):\n'
        "                raise ValueError('composite_unsupported')\n"
        + RAISE_CB_CALL,
    )

    # 3. Destruction & toggle handler mutants (9)
    yield m("omit_delete_ask", "cb_my_orders_delete_ask", RAISE_CB_CALL, "")
    yield m("omit_delete_confirm", "cb_my_orders_delete_confirm", RAISE_DEL_DIRECT, "")
    yield m(
        "omit_delete_confirm_direct_bank",
        "_p8_direct_delete_is_comp",
        '        if kind_c == "c":',
        '        if False:',
    )
    yield m(
        "delete_confirm_foreign_disclosure",
        "_p8_direct_delete_is_comp",
        'if cfg is not None and cfg["assigned_user_id"] == user_tg_id:',
        'if cfg is not None:',
    )
    yield m("omit_cut_ask", "cb_service_cut_ask", RAISE_CB_CALL, "")
    yield m("omit_cut_confirm", "cb_service_cut_confirm", RAISE_CB_UID, "")
    yield m("omit_toggle", "cb_service_toggle", RAISE_CB_UID, "")
    yield m(
        "cut_ask_after_test_check",
        "cb_service_cut_ask",
        RAISE_CB_CALL
        + '        if not item or item["kind"] != "custom":\n'
        '            await call.answer("این مورد یافت نشد.", show_alert=True)\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await call.answer("این قابلیت برای کانفیگ تست در دسترس نیست.", show_alert=True)\n'
        '            return',
        '        if not item or item["kind"] != "custom":\n'
        '            await call.answer("این مورد یافت نشد.", show_alert=True)\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await call.answer("این قابلیت برای کانفیگ تست در دسترس نیست.", show_alert=True)\n'
        '            return\n'
        + RAISE_CB_CALL.rstrip("\n"),
    )
    yield m(
        "toggle_after_test_check",
        "cb_service_toggle",
        RAISE_CB_UID
        + '        if not item or item["kind"] != "custom":\n'
        '            await call.answer("این مورد یافت نشد.", show_alert=True)\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await call.answer("این قابلیت برای کانفیگ تست در دسترس نیست.", show_alert=True)\n'
        '            return',
        '        if not item or item["kind"] != "custom":\n'
        '            await call.answer("این مورد یافت نشد.", show_alert=True)\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await call.answer("این قابلیت برای کانفیگ تست در دسترس نیست.", show_alert=True)\n'
        '            return\n'
        + RAISE_CB_UID.rstrip("\n"),
    )

    # 4. T050w-ab handler mutants (8)
    yield m("omit_autorenew", "cb_service_autorenew_toggle", ALERT_CB_UID, "")
    yield m("omit_rename_ask", "cb_service_rename_ask", ALERT_CB_CALL, "")
    yield m("omit_rename_receive", "service_rename_receive", MSG_UID, "")
    yield m("omit_transfer_ask", "cb_service_transfer_ask", ALERT_CB_CALL, "")
    yield m("omit_transfer_receive", "service_transfer_receive", MSG_UID, "")
    yield m("omit_transfer_confirm", "cb_service_transfer_confirm", ALERT_CB_UID, "")
    yield m(
        "autorenew_after_test_check",
        "cb_service_autorenew_toggle",
        ALERT_CB_UID
        + '        if not item or item["kind"] != "custom":\n'
        '            await call.answer("این مورد یافت نشد.", show_alert=True)\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await call.answer("این قابلیت برای کانفیگ تست در دسترس نیست.", show_alert=True)\n'
        '            return',
        '        if not item or item["kind"] != "custom":\n'
        '            await call.answer("این مورد یافت نشد.", show_alert=True)\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await call.answer("این قابلیت برای کانفیگ تست در دسترس نیست.", show_alert=True)\n'
        '            return\n'
        + ALERT_CB_UID.rstrip("\n"),
    )
    yield m(
        "transfer_confirm_wrong_reason",
        "cb_service_transfer_confirm",
        "await call.answer('این قابلیت برای سرویس composite در دسترس نیست.', show_alert=True)",
        "await call.answer('این قابلیت در دسترس نیست.', show_alert=True)",
    )

    # 5. AI-dispatch handler mutants (11)
    yield m("omit_ai_renew_target", "_ai_finalize_wallet_renewal", RAISE_AI, "")
    yield m("omit_ai_renew_sku", "_ai_finalize_wallet_renewal", RAISE_AI_SKU, "")
    yield m(
        "ai_renew_after_test_check",
        "_ai_finalize_wallet_renewal",
        RAISE_AI
        + '        if not item or item["kind"] not in ("config", "custom"):\n'
        '            await message.answer("⛔️ این سرویس دیگر یافت نشد (شاید قبلاً حذف شده).")\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await message.answer("⛔️ این قابلیت برای کانفیگ تست در دسترس نیست.")\n'
        '            return',
        '        if not item or item["kind"] not in ("config", "custom"):\n'
        '            await message.answer("⛔️ این سرویس دیگر یافت نشد (شاید قبلاً حذف شده).")\n'
        '            return\n'
        '        if _is_test_item(item):\n'
        '            await message.answer("⛔️ این قابلیت برای کانفیگ تست در دسترس نیست.")\n'
        '            return\n'
        + RAISE_AI.rstrip("\n"),
    )
    yield m("omit_ai_toggle_autorenew", "_ai_toggle_auto_renew", RAISE_AI, "")
    yield m("omit_ai_toggle_enabled", "_ai_toggle_service_enabled", RAISE_AI, "")
    yield m("omit_ai_rename", "_ai_rename_service", RAISE_AI, "")
    yield m("omit_ai_qr", "_ai_send_service_qr", RAISE_AI, "")
    yield m("omit_ai_links", "_ai_send_individual_configs", RAISE_AI, "")
    yield m("omit_ai_regen", "_ai_regenerate_service_access", RAISE_AI, "")
    yield m("omit_ai_transfer", "_ai_transfer_service", RAISE_AI, "")
    yield m("omit_ai_delete", "_ai_delete_service", RAISE_AI, "")
