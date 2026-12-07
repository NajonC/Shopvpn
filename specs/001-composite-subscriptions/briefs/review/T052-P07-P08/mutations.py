"""Deterministic mutations of actual reviewed production guards, never a reference."""
import ast

SOURCES = ["handlers_admin.py", "admin_panel/server.py", "admin_panel/config_delivery_web.py", "composite/identification.py"]
TG, WEB, DELIVERY, IDENT = SOURCES
P = "tests/integration/test_composite_"
ORIGINS = [P + "t052_p07_p08_admin_origins.py"]
HELPERS = [P + "t052_p07_reseller_continuations.py"]
MANAGEMENT = [P + "t052_p08_web_management.py"]
STAFF = [P + "admin_stock_and_staff_review_guards.py"]
QUOTE = [P + "telegram_review_quote.py", P + "telegram_stored_review.py"]
TERMINATE = [P + "telegram_termination.py", P + "stored_termination.py"]
INITIAL = [P + "admin_initial_supply.py", *MANAGEMENT]
GUARDS = []


def guard(path, fn, needle, targets):
    GUARDS.append((path, fn, needle, targets))


for fn in ["cb_order_approve", "cb_order_reject"]:
    guard(TG, fn, "admin_order_is_composite", ORIGINS)
guard(TG, "cb_view_order", "allow_composite_receipt_review", STAFF)
guard(TG, "cb_pick_product_for_configs", "row_is_composite", STAFF)
guard(TG, "process_add_configs", "row_is_composite", STAFF)
guard(TG, "cb_admin_random_cfg_pick", "row_is_composite", [P + "gift_admin_issuance.py::test_admin_random_issuance"])
guard(TG, "cb_admin_referral_freeconfig_setprod", "row_is_composite", [P + "hardening_toctou_diagnostics_referral.py::test_p14_referral_freeconfig_setprod"])
for provider in ["crypto", "abangateway", "blupal", "noapay"]:
    tests = [P + provider + "_admin.py"]
    for action in ["view", "cancel"]:
        guard(TG, f"cb_{action}_{provider}_invoice", "invoice_is_composite", tests)
    if provider != "crypto":
        guard(TG, f"cb_check_{provider}_invoice", "invoice_is_composite", [P + "selected_admin_provider_status.py"])
for fn in ["cb_resreq_approve", "cb_resreq_panel", "process_resreq_price", "cb_resreq_payment_methods"]:
    guard(TG, fn, "reseller_request_is_composite", QUOTE)
for fn in ["_resreq_show_payment_methods", "_resreq_apply_percent", "cb_resreq_accept_percent"]:
    guard(TG, fn, "reseller_request_is_composite", HELPERS)
for fn in ["cb_resreq_reject", "cb_resreq_payreject", "process_resreq_reject_reason", "cb_resreq_admin_cancel"]:
    guard(TG, fn, "reseller_request_is_composite", TERMINATE)
guard(TG, "cb_resreq_payok", "reseller_request_is_composite", [P + "payment_approval_callers.py::test_approval_own_claim"])
guard(TG, "_finalize_no_bot_reseller_request", "reseller_request_is_composite", [P + "no_bot_fulfillment.py"])
for fn in ["api_approve_order", "api_reject_order"]:
    guard(WEB, fn, "admin_order_is_composite", ORIGINS)
guard(WEB, "_admin_get_custom_config_or_404", "service_is_composite", [P + "admin_custom_mutations.py", *MANAGEMENT])
guard(WEB, "api_user_config_disable", "service_is_composite", MANAGEMENT)
for fn in ["api_user_config_delete", "api_delete_config"]:
    guard(WEB, fn, "service_is_composite", [P + "admin_bank_delete.py"])
guard(WEB, "api_add_configs", "row_is_composite", STAFF)
guard(WEB, "api_reseller_self_fixed", "body.service_kind", [P + "reseller_web_guards.py"])
guard(WEB, "api_reseller_self_fixed", "row_is_composite(product)", [P + "reseller_web_guards.py"])
guard(WEB, "api_reseller_self_custom", "body.service_kind", [P + "reseller_web_guards.py"])
guard(WEB, "api_edit_reseller", "any(row_is_composite", [P + "admin_initial_supply.py::test_patch_supply_before_profile_credit_audit"])
guard(WEB, "api_edit_reseller", "row_is_composite(inv_row)", [P + "replacement_inventory.py"])
guard(WEB, "api_adjust_reseller_product_inventory", "row_is_composite", [P + "admin_inventory_supply.py"])
for fn in ["api_quote_reseller_request", "api_reject_reseller_request", "api_cancel_reseller_request"]:
    guard(WEB, fn, "reseller_request_is_composite", [P + "web_request_decisions.py", P + "web_stored_decisions.py"])
guard(WEB, "api_approve_reseller_request_payment", "reseller_request_is_composite", [P + "payment_approval_callers.py"])
guard(WEB, "_finalize_no_bot_reseller_request_web", "reseller_request_is_composite", [P + "no_bot_fulfillment.py"])
guard(WEB, "_prepare_fixed_tier_supply_items", "any(row_is_composite", INITIAL)
guard(DELIVERY, "deliver_config_to_user_web", "composite", [P + "t052_p08_web_delivery.py"])

FILTERS = [
    ("cb_admin_add_configs", STAFF),
    ("cb_admin_random_cfg", [P + "gift_admin_issuance.py::test_admin_random_issuance"]),
    ("cb_admin_referral_freeconfig_product", [P + "hardening_toctou_diagnostics_referral.py::test_p14_referral_freeconfig_product_menu"]),
    ("cb_admin_reseller_requests_menu", [P + "open_request_selectors.py"]),
]
for provider in ["crypto", "abangateway", "blupal", "noapay"]:
    for fn in [f"cb_admin_{provider}_payments", f"cb_cancel_{provider}_invoice"]:
        FILTERS.append((fn, [P + provider + "_admin.py"]))


def function(source, name):
    candidates = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(candidates) == 1, (name, len(candidates))
    return candidates[0]


def span(source, node):
    lines = source.encode().splitlines(keepends=True)
    return sum(map(len, lines[:node.lineno - 1])) + node.col_offset, sum(map(len, lines[:node.end_lineno - 1])) + node.end_col_offset


def replace_node(source, node, replacement):
    start, end = span(source, node)
    return (source.encode()[:start] + replacement.encode() + source.encode()[end:]).decode()


def selected_guard(source, name, needle):
    fn = function(source, name)
    found = [n for n in ast.walk(fn) if isinstance(n, ast.If) and needle in ast.get_source_segment(source, n.test)]
    assert len(found) == 1, (name, needle, len(found))
    return found[0]


def move_after(source, statement, anchor):
    lines = source.splitlines(keepends=True)
    a, b = statement.lineno - 1, statement.end_lineno
    end = anchor.end_lineno
    assert b <= anchor.lineno - 1
    return "".join(lines[:a] + lines[b:end] + lines[a:b] + lines[end:])


def variants(baseline):
    for path, fn, needle, tests in GUARDS:
        source = baseline[path]
        node = selected_guard(source, fn, needle)
        for label, value in [("missing", "False"), ("overstrict", "True")]:
            yield f"{fn}-{needle.split('(')[0].replace('.', '_')}-{label}", path, replace_node(source, node.test, value), tests
    for fn, tests in FILTERS:
        source = baseline[TG]
        calls = [n for n in ast.walk(function(source, fn)) if isinstance(n, ast.Call)
                 and len(n.args) >= 3 and isinstance(n.args[0], ast.Name) and n.args[0].id == "_filter_composite_rows"]
        assert len(calls) == 1, (fn, len(calls))
        for label, value in [("missing-filter", "False"), ("overstrict-filter", "True")]:
            yield fn + "-" + label, TG, replace_node(source, calls[0].args[2], f"lambda row: {value}"), tests
    source = baseline[TG]
    node = selected_guard(source, "cb_admin_pending_orders", "allow_composite_receipt_review")
    for label, value in [("staff-visible", "False"), ("owner-exception-lost", "True")]:
        yield "pending-queue-" + label, TG, replace_node(source, node.test, value), STAFF
    # Keep the callback check but lose the extra admin authority to inspect a
    # foreign target; the original owned-order classifier intentionally refuses
    # to use another owner's originating purchase.
    for path, helper in [(IDENT, "admin_order_is_composite")]:
        source = baseline[path]
        node = selected_guard(source, helper, '_row_get(order, "is_renewal")')
        yield helper + "-foreign-target-missed", path, replace_node(source, node.test, "False"), ORIGINS
        node = selected_guard(source, helper, '_row_get(order, "status")')
        yield helper + "-pending-fault-swallowed", path, replace_node(source, node.test, "False"), ORIGINS
        tests = [P + "web_admin_stock_alerts.py"]
        yield helper + "-terminal-fault-overstrict", path, replace_node(source, node.test, "True"), tests
    for path, fn in [(TG, "cb_order_approve"), (TG, "cb_order_reject"), (WEB, "api_approve_order"), (WEB, "api_reject_order")]:
        source = baseline[path]
        needle = "admin_order_is_composite"
        guard_node = selected_guard(source, fn, needle)
        effect = "claim_order" if "approve" in fn else "reject_order"
        anchors = [n for n in function(source, fn).body if isinstance(n, ast.If) and effect in ast.get_source_segment(source, n.test)]
        assert len(anchors) == 1
        yield fn + "-late-after-" + effect, path, move_after(source, guard_node, anchors[0]), ORIGINS
    for provider in ["abangateway", "blupal", "noapay"]:
        fn = f"cb_check_{provider}_invoice"
        source = baseline[TG]
        node = selected_guard(source, fn, "invoice_is_composite")
        anchors = [n for n in function(source, fn).body if isinstance(n, ast.Expr) and "در حال بررسی" in ast.get_source_segment(source, n)]
        assert len(anchors) == 1
        yield fn + "-late-after-progress", TG, move_after(source, node, anchors[0]), [P + "selected_admin_provider_status.py"]
    for action in ["toggle", "rename", "auto_renew", "transfer", "cut_access", "delete"]:
        fn = "api_admin_custom_config_" + action
        source = baseline[WEB]
        calls = [n for n in ast.walk(function(source, fn)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_admin_get_custom_config_or_404"]
        assert len(calls) == 1
        kw, = [kw for kw in calls[0].keywords if kw.arg == "allow_composite"]
        yield fn + "-admission-omitted", WEB, replace_node(source, kw.value, "True"), [P + "admin_custom_mutations.py", *MANAGEMENT]
    source = baseline[WEB]
    node = selected_guard(source, "api_change_user_reseller_tier", 'tier["model"] == "fixed_product"')
    yield "change-tier-late-after-wipe", WEB, replace_node(source, node.test, "False"), MANAGEMENT
    source = baseline[DELIVERY]
    fn = function(source, "deliver_config_to_user_web")
    node = selected_guard(source, fn.name, "db is not None")
    anchor, = [n for n in fn.body if isinstance(n, ast.Assign) and "_delivery_flags" in ast.get_source_segment(source, n)]
    yield "web-delivery-late-after-settings", DELIVERY, move_after(source, node, anchor), [P + "t052_p08_web_delivery.py"]

    source = baseline[DELIVERY]
    fn = function(source, "deliver_config_to_user_web")
    fallback, = [n for n in ast.walk(fn) if isinstance(n, ast.Assign) and "conn=conn" in ast.get_source_segment(source, n)]
    for label, value in [("missing", "False"), ("overstrict", "True")]:
        yield "web-delivery-fallback-" + label, DELIVERY, replace_node(source, fallback.value, value), [P + "t052_p08_web_delivery.py"]
    handler, = [n for n in ast.walk(fn) if isinstance(n, ast.ExceptHandler) and "get_conn" in ast.get_source_segment(source, n)]
    replacement = "except Exception:\n" + " " * (handler.col_offset + 4) + "composite = False"
    yield "web-delivery-unavailable-db-fail-open", DELIVERY, replace_node(source, handler, replacement), [P + "t052_p08_web_delivery.py"]


def baseline_targets(baseline):
    return sorted({test for _, _, _, tests in variants(baseline) for test in tests})
