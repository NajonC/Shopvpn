"""Deterministic, source-scoped mutations of the real P09/P10 production guards."""
import ast
import re

SOURCES = ["handlers_user.py", "database.py", "custom_gateway_payment.py", "composite/identification.py"]
T = lambda name: "tests/integration/test_composite_" + name + ".py"
ORIGIN = T("t052_p09_receipt_origins")
CUSTOM = T("t052_p10_custom_gateway")
LISTS = T("t052_p10_supported_lists")
DIAG = T("hardening_toctou_diagnostics_referral") + "::test_p14_telegram_mixed_list_diagnostics"


def function(source, name):
    found = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(found) == 1, name
    node = found[0]
    lines = source.splitlines(keepends=True)
    start, end = sum(map(len, lines[:node.lineno - 1])), sum(map(len, lines[:node.end_lineno]))
    return node, start, end, source[start:end]


def change(source, name, old, new, count=1):
    _, start, end, chunk = function(source, name)
    assert chunk.count(old) == count, (name, old, chunk.count(old), count)
    return source[:start] + chunk.replace(old, new) + source[end:]


def conditions(source, name):
    node, _, _, _ = function(source, name)
    return sorted([n for n in ast.walk(node) if isinstance(n, ast.If)
                   and "composite" in ast.get_source_segment(source, n.test)], key=lambda n: n.lineno)


def variants(baseline):
    user = baseline["handlers_user.py"]
    emitted = set()
    def emit(name, path, source, tests):
        assert name not in emitted and source != baseline[path]
        emitted.add(name)
        ast.parse(source)
        return name, path, source, tests

    direct = {
        "_open_product_from_deeplink": [T("catalog_coupon_continuations")],
        "_handle_referral_invite_rewards": [T("gift_admin_issuance") + "::test_referral_gift"],
        "_require_non_composite_product": [T("catalog_coupon_continuations")],
        "_require_non_composite_order": [T("order_card_crypto_entry"), T("cancel_trial_entry") + "::test_cancellation"],
        "_refuse_if_composite_invoice": [T("selected_card_status"), T("selected_provider_status")],
        "cb_product": [T("catalog_coupon_continuations")],
        "_cb_qty_change": [T("catalog_coupon_continuations")],
        "process_discount_code": [T("catalog_coupon_continuations")],
        "_buy_start": [T("purchase_naming_continuations")],
        "cb_check_card_auto": [T("selected_card_status")],
        "cb_check_abangateway": [T("selected_provider_status")],
        "cb_check_blupal": [T("selected_provider_status")],
        "cb_check_noapay": [T("selected_provider_status")],
        "receive_receipt": [ORIGIN],
        "_deliver_test_plan": [T("cancel_trial_entry") + "::test_trial_entry"],
        "cb_user_test_plan_pick": [T("cancel_trial_entry") + "::test_trial_entry"],
        "reseller_panel_open": [T("reseller_fixed_callers"), DIAG],
        "cb_reseller_fixed_product": [T("reseller_fixed_callers")],
        "cb_reseller_fixed_random_username": [T("reseller_fixed_callers")],
        "reseller_fixed_product_username": [T("reseller_fixed_callers")],
        "_resreq_finalize": [LISTS, T("reseller_request_callers") + "::test_supply_request_selection"],
        "reseller_request_supply_product": [LISTS, T("reseller_request_callers") + "::test_supply_request_selection"],
        "reseller_request_supply_qty": [LISTS, T("reseller_request_callers") + "::test_supply_request_selection"],
        "reseller_request_pay": [T("reseller_user_selectors")],
        "_send_reseller_payment_menu": [T("user_request_menu_cancel")],
        "reseller_request_choose_payment": [T("reseller_request_callers") + "::test_request_payment"],
        "reseller_request_payment_phone": [T("reseller_request_callers") + "::test_request_phone"],
        "reseller_request_cancel": [T("user_request_menu_cancel")],
        "reseller_request_receipt_catch": [ORIGIN, T("reseller_request_callers") + "::test_request_receipt", T("order_receipt_fallback")],
        "_my_orders_items": [LISTS, DIAG],
    }
    for fn, tests in direct.items():
        seen = set()
        for i, node in enumerate(conditions(user, fn)):
            old = ast.get_source_segment(user, node.test)
            if old in seen:
                continue
            seen.add(old)
            for value, label in [("False", "missing"), ("True", "strict")]:
                if "str(exc)" in old and value == "True":
                    continue
                # Parent boolean/loop expressions can contain nested composite names;
                # replace only the selected condition, never nested functions.
                chunk = function(user, fn)[3]
                source = change(user, fn, old, value, count=chunk.count(old))
                if fn == "reseller_request_supply_product" and old == "row_is_composite(product)" and value == "False":
                    other = next(n for n in conditions(source, fn) if "reseller_request_is_composite" in ast.get_source_segment(source, n.test))
                    source = change(source, fn, ast.get_source_segment(source, other.test), "False")
                yield emit(f"{fn}-{i}-{label}", "handlers_user.py", source, tests)

    # Guard calls with no conditional at the caller. The shared card helper and
    # buy_start are redundant masks for their outer entry guards: remove both
    # together to demonstrate detection of loss of the underlying admission rule.
    calls = {
        "cb_enter_code": ("await _require_non_composite_product(product_id_int)", [T("catalog_coupon_continuations")]),
        "_apply_pending_discount": ("await _require_non_composite_product(product_id)", [T("catalog_coupon_continuations")]),
        "buy_receive_config_name": ("await _require_non_composite_product(int(product_id))", [T("purchase_naming_continuations")]),
        "cb_pay_crypto_order": ("await _require_non_composite_order(order)", [T("order_card_crypto_entry")]),
        "cb_pay_abangateway_order": ("await _require_non_composite_order(order)", [T("order_gateway_phone_entry")]),
        "cb_pay_blupal_order": ("await _require_non_composite_order(order)", [T("order_gateway_phone_entry")]),
        "cb_pay_noapay_order": ("await _require_non_composite_order(order)", [T("order_gateway_phone_entry")]),
        "receive_customgw_phone_order": ("await _require_non_composite_order(order)", [T("order_gateway_phone_entry")]),
        "cb_cancel_flow": ("await _require_non_composite_order(order)", [T("cancel_trial_entry") + "::test_cancellation"]),
        "cancel_customgw_phone_order": ("await _require_non_composite_order(order)", [T("cancel_trial_entry") + "::test_cancellation"]),
        "cancel_customgw_phone_renewal": ("await _require_non_composite_order(order)", [T("cancel_trial_entry") + "::test_cancellation"]),
    }
    for fn, (old, tests) in calls.items():
        for label, replacement in [("missing", "pass"), ("strict", 'raise ValueError("composite_unsupported")')]:
            yield emit(fn + "-" + label, "handlers_user.py", change(user, fn, old, replacement), tests)
    for outer, helper, tests in [
        ("cb_pay_card_auto_order", "_send_card_auto_details", [T("order_card_crypto_entry")]),
        ("cb_pay_customgw_order", "_send_customgw_invoice", [T("order_gateway_phone_entry")]),
    ]:
        source = change(user, outer, "await _require_non_composite_order(order)", "pass")
        test = ast.get_source_segment(source, conditions(source, helper)[0].test)
        source = change(source, helper, test, "False")
        yield emit(outer + "-shared-family-missing", "handlers_user.py", source, tests)
    source = change(user, "cb_buy_random_config_name", "await _require_non_composite_product(int(product_id))", "pass")
    source = change(source, "_buy_start", ast.get_source_segment(source, conditions(source, "_buy_start")[0].test), "False")
    yield emit("random-buy-admission-family-missing", "handlers_user.py", source, [T("purchase_naming_continuations")])

    for fn, tests in [("get_test_config", [T("cancel_trial_entry") + "::test_trial_entry"]),
                      ("_load_resreq_fixed_products", [T("reseller_fixed_tier_fsm"), T("reseller_request_callers") + "::test_supply_request_selection"]),
                      ("cb_service_renew_start", [DIAG])]:
        for value, label in [("True", "missing"), ("False", "strict")]:
            yield emit(fn + "-filter-" + label, "handlers_user.py", change(user, fn, "not row_is_composite(p)", value), tests)
    for fn in ["reseller_request_volume", "_resreq_after_basics", "_resreq_step_supply_model", "reseller_request_miniapp", "reseller_request_supply_model"]:
        yield emit(fn + "-late-catalog-admission", "handlers_user.py", change(user, fn,
            "await _load_resreq_fixed_products()", "await asyncio.to_thread(db.get_reseller_fixed_products)"), [T("reseller_fixed_tier_fsm"), LISTS])

    # Move receipt refusal after the first sensitive operation without disabling it.
    for fn in ["receive_receipt", "reseller_request_receipt_catch"]:
        node = next(n for n in conditions(user, fn) if "_classify_with_conn" in ast.get_source_segment(user, n.test))
        lines = user.splitlines(keepends=True)
        block = "".join(lines[node.lineno - 1:node.end_lineno])
        source = change(user, fn, block, "")
        anchor = '        file_id, receipt_type = _receipt_payload(message)\n' if fn == "receive_receipt" else '            file_id, receipt_type = _receipt_payload(message)\n'
        if fn == "reseller_request_receipt_catch":
            # Scope to the selected fallback order, not the earlier request branch.
            source = change(source, fn, '        if order:\n', '        if order:\n            _receipt_payload(message)\n')
            source = change(source, fn, '        if order:\n            _receipt_payload(message)\n', '        if order:\n            _receipt_payload(message)\n' + block)
        else:
            source = change(source, fn, anchor, anchor + block)
        yield emit(fn + "-late-payload", "handlers_user.py", source, [ORIGIN])

    ident = baseline["composite/identification.py"]
    mutations = [
        ("bank-forward-origin-missing", "_config_is_composite", 'order_id = _row_get(service, "order_id")', 'order_id = None'),
        ("bank-reverse-origin-missing", "_config_is_composite", 'reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)', 'reverse_orders = []'),
        ("custom-origin-missing", "_custom_is_composite", 'return _matching_order_is_composite(', 'return False and _matching_order_is_composite('),
        ("origin-owner-filter-missing", "_matching_order_is_composite", '_row_get(order, "user_id") != expected_owner_id', 'False'),
        ("origin-current-owner-rejected", "_matching_order_is_composite", '_row_get(order, "user_id") != expected_owner_id', 'True'),
        ("unassigned-bank-overstrict", "_matching_order_is_composite", 'return allow_unowned and _order_is_composite(', 'return False and _order_is_composite('),
        ("stock-namespace-missing", "_order_is_composite", 'target_kind in {"config", "stock"}', 'target_kind == "config"'),
    ]
    for name, fn, old, new in mutations:
        yield emit(name, "composite/identification.py", change(ident, fn, old, new), [ORIGIN])

    db = baseline["database.py"]
    old = 'not row_is_composite(free_product) and not row_is_composite(stored_product)'
    for label, value in [("missing", "True"), ("strict", "False"),
                         ("native-missing", "not row_is_composite(free_product)"),
                         ("projected-missing", "not row_is_composite(stored_product)")]:
        yield emit("referral-claim-" + label, "database.py", change(db, "apply_referral_invite_rewards", old, value),
                   [ORIGIN + "::test_composite_referral_gift_does_not_commit_claim_before_delivery"])
    custom = baseline["custom_gateway_payment.py"]
    for label, value in [("missing", "False"), ("strict", "True")]:
        yield emit("custom-invoice-" + label, "custom_gateway_payment.py", change(custom, "create_invoice_for",
            "payment_ref_is_composite(db, kind, ref_id)", value), [CUSTOM])
    for fn in ["cb_account_orders", "cb_my_orders_back", "cb_my_orders_view"]:
        yield emit(fn + "-supported-list-admission-missing", "handlers_user.py",
                   change(user, fn, "exclude_composite=True", "exclude_composite=False"), [DIAG])
    yield emit("unrelated-legacy-refresh-overstrict", "handlers_user.py",
               change(user, "_show_my_orders_list", "exclude_composite: bool = False", "exclude_composite: bool = True"),
               [T("telegram_transfer_confirm_guards") + "::test_composite_sibling_allows_transfer_confirm"])
