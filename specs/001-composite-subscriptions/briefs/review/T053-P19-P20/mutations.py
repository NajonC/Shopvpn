"""Deterministic missing, late, parent-only and overstrict real-source mutations."""
import ast
import textwrap

SOURCES = ["handlers_user.py", "ai_support.py"]
ROOT = "tests/integration/"
P19 = ROOT + "test_composite_t053_p19_ai_admission.py"
P20 = ROOT + "test_composite_t053_p20_ai_parent_admission.py"
PURCHASE = ROOT + "test_composite_ai_purchase_dispatch.py::test_ai_purchase_dispatch"
CONFIRM = ROOT + "test_composite_ai_confirmation_dispatch.py::test_ai_confirmation_dispatch"
PARENT = ROOT + "test_composite_ai_parent_resolution_guards.py"
TPARENT = ROOT + "test_composite_telegram_service_and_ai_parent_guards.py"
MUTATE = ROOT + "test_composite_ai_mutation_dispatch.py::test_ai_mutation_dispatch"


def function(source, name):
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(nodes) == 1, (name, len(nodes))
    return nodes[0]


def replace(source, node, text=""):
    lines = source.splitlines(True)
    return "".join(lines[:node.lineno - 1]) + text + "".join(lines[node.end_lineno:])


def expr(source, node, value):
    lines = source.splitlines(True)
    a = sum(map(len, lines[:node.lineno - 1])) + node.col_offset
    b = sum(map(len, lines[:node.end_lineno - 1])) + node.end_col_offset
    return source[:a] + value + source[b:]


def moved(source, node, after, wrapper=None):
    lines = source.splitlines(True)
    text = textwrap.dedent("".join(lines[node.lineno - 1:node.end_lineno]))
    indent = after.col_offset
    if wrapper:
        text = wrapper + ":\n" + textwrap.indent(text, "    ")
    text = textwrap.indent(text, " " * indent)
    for a, b, value in sorted([(node.lineno - 1, node.end_lineno, ""), (after.end_lineno, after.end_lineno, text)], reverse=True):
        lines[a:b] = [value]
    return "".join(lines)


def find(nodes, snippet):
    found = [n for n in nodes if snippet in ast.unparse(n)]
    assert len(found) == 1, (snippet, len(found))
    return found[0]


def variants(base):
    ai, hs = base["ai_support.py"], base["handlers_user.py"]
    def result(name, path, source, tests, rule):
        assert source != base[path], name
        ast.parse(source)
        return name, {path: source}, tests, rule

    wallet = function(ai, "_tool_request_purchase_with_wallet")
    read = next(n for n in wallet.body if isinstance(n, ast.FunctionDef))
    inner = find([n for n in read.body if isinstance(n, ast.If)], "row_is_composite")
    outer = find([n for n in wallet.body if isinstance(n, ast.If)], "row_is_composite")
    wtests = [P19 + "::test_wallet_preflight_before_payment_or_balance_reads"]
    missing = replace(replace(ai, outer), inner)
    yield result("P19-wallet-missing-both", "ai_support.py", missing, wtests, "Wallet admission before stock/payment/balance reads and actionable result")
    yield result("P19-wallet-missing-early", "ai_support.py", replace(ai, inner), wtests, "Late outer refusal cannot excuse earlier stock/payment/balance reads")
    after = find([n for n in read.body if isinstance(n, ast.Assign)], "db.get_wallet_credit")
    yield result("P19-wallet-late", "ai_support.py", moved(ai, inner, after), wtests, "Wallet guard before all processing reads")
    source = expr(ai, outer.test, "True")
    # Locate the nested _read within this exact wallet tool, never another tool.
    read2 = next(n for n in function(source, "_tool_request_purchase_with_wallet").body if isinstance(n, ast.FunctionDef))
    inner2 = find([n for n in read2.body if isinstance(n, ast.If)], "row_is_composite")
    yield result("P19-wallet-overstrict", "ai_support.py", expr(source, inner2.test, "True"), wtests, "Ordinary stock and automatic wallet purchases remain allowed")

    chat = function(hs, "ai_chat_receive")
    admission = sorted([n for n in ast.walk(chat) if isinstance(n, ast.If) and "row_is_composite" in ast.unparse(n.test)], key=lambda n: n.lineno)
    assert len(admission) == 2
    show, execute = admission
    stock = find([n for n in ast.walk(chat) if isinstance(n, ast.Assign)], "db.count_available_configs")
    for suffix, source, tests in [
        ("missing", replace(hs, show), [PURCHASE + "[dict-composite-direct-show_product]"]),
        ("late", moved(hs, show, stock), [PURCHASE + "[dict-composite-direct-show_product]"]),
        ("overstrict", expr(hs, show.test, "True"), [PURCHASE + "[dict-legacy-direct-show_product]"]),
    ]:
        yield result("P19-show-" + suffix, "handlers_user.py", source, tests, "Selected product preflight before stock/wallet/card disclosure; valid legacy preserved")

    invoke = find([n for n in ast.walk(chat) if isinstance(n, ast.Expr)], "_ai_finalize_wallet_purchase(")
    for suffix, source, tests in [
        ("missing", replace(hs, execute), [PURCHASE + "[dict-composite-direct-funded]"]),
        ("late", moved(hs, execute, invoke), [PURCHASE + "[dict-composite-direct-funded]"]),
        ("overstrict", expr(hs, execute.test, "True"), [PURCHASE + "[dict-legacy-direct-funded]"]),
    ]:
        yield result("P19-dispatch-purchase-" + suffix, "handlers_user.py", source, tests, "AI dispatch rejects before invoking independent legacy finalizer, whose sanitized message contract is preserved")

    buy = function(hs, "_ai_finalize_wallet_purchase")
    guard = find([n for n in buy.body if isinstance(n, ast.If)], "row_is_composite")
    payment = find([n for n in buy.body if isinstance(n, ast.Expr)], "db.add_wallet_credit")
    for suffix, source, tests in [
        ("missing", replace(hs, guard), [ROOT + "test_composite_telegram_inline_stock_alerts.py::test_composite_ai_actual_execution_refuses_before_money"]),
        ("late", moved(hs, guard, payment), [ROOT + "test_composite_telegram_inline_stock_alerts.py::test_composite_ai_actual_execution_refuses_before_money"]),
        ("overstrict", expr(hs, guard.test, "True"), [PURCHASE + "[dict-legacy-direct-funded]"]),
    ]:
        yield result("P19-finalize-purchase-" + suffix, "handlers_user.py", source, tests, "Independent finalizer preflight before stock/payment/tier/wallet/order/debit/provider/delivery")

    confirms = [("regenerate", "_ai_regenerate_service_access", "regenerate_service_access"),
                ("transfer", "_ai_transfer_service", "transfer_service"),
                ("delete", "_ai_delete_service", "delete_service")]
    for short, name, action in confirms:
        fn = function(hs, name)
        guard = find([n for n in fn.body if isinstance(n, ast.Expr)], "_require_non_composite_my_orders_item")
        message = find([n for n in fn.body if isinstance(n, ast.Expr)], "message.answer")
        tests = [CONFIRM + f"[dict-composite-{action}-custom]"]
        for suffix, source, selected in [
            ("missing", replace(hs, guard), tests),
            ("late", moved(hs, guard, message), tests),
            ("overstrict", replace(hs, guard, " " * guard.col_offset + 'raise ValueError("composite_unsupported")\n'), [CONFIRM + f"[dict-legacy-{action}-custom]"]),
            ("local-marker-only", replace(hs, guard, " " * guard.col_offset + 'if row_is_composite(item.get("custom") or item.get("config") or item.get("order")):\n' + " " * (guard.col_offset + 4) + 'raise ValueError("composite_unsupported")\n'), [TPARENT + "::test_ai_dispatch_custom_parent_composite_refused", TPARENT + "::test_ai_dispatch_bank_parent_composite_refused"]),
        ]:
            yield result("P19-confirm-" + short + "-" + suffix, "handlers_user.py", source, selected, "Owned typed-parent confirmation admission precedes all UI; legacy confirmations allowed")

    prepare = function(ai, "_prepare_renewal")
    guard = find([n for n in prepare.body if isinstance(n, ast.If)], "_service_target_is_composite")
    wallet_read = find([n for n in prepare.body if isinstance(n, ast.Assign)], "db.get_wallet_credit")
    for suffix, source, tests in [
        ("missing", replace(ai, guard), [P20 + "::test_null_forward_bank_origin_preflight", PARENT + "::test_ai_custom_tools_parent_composite_refused"]),
        ("late", moved(ai, guard, wallet_read), [P20 + "::test_null_forward_bank_origin_preflight"]),
        ("overstrict", expr(ai, guard.test, "True"), [P20 + "::test_null_forward_bank_origin_preflight"]),
        ("local-marker-only", expr(ai, guard.test, 'row_is_composite(target.get("custom") or target.get("config"))'), [P20 + "::test_null_forward_bank_origin_preflight"]),
    ]:
        yield result("P20-renewal-target-" + suffix, "ai_support.py", source, tests, "Independent renewal typed target before test/stock/rates/SKU/wallet, including NULL-forward reverse links")

    product_reader = next(n for n in ast.walk(prepare) if isinstance(n, ast.FunctionDef) and n.name == "_read_product")
    pg = find([n for n in product_reader.body if isinstance(n, ast.If)], "row_is_composite")
    full = next(n for n in prepare.body if isinstance(n, ast.If) and ast.unparse(n.test) == "mode == 'full'")
    outer = find([n for n in full.body if isinstance(n, ast.If)], "row_is_composite")
    tests = [P20 + "::test_full_sku_preflight_before_wallet_read"]
    for suffix, source in [
        ("missing-both", replace(replace(ai, outer), pg)),
        ("missing-inner", replace(ai, pg)),
        ("missing-outer", replace(ai, outer)),
        ("late", moved(ai, outer, wallet_read, 'if mode == "full"')),
    ]:
        yield result("P20-renewal-sku-" + suffix, "ai_support.py", source, tests, "Actual full renewal SKU before price/summary/wallet; inactive/nonauto composite still classified")
    yield result("P20-renewal-sku-overstrict", "ai_support.py", expr(ai, outer.test, "True"), tests, "Valid full renewal SKU remains allowed, invalid ordinary products retain not-found")

    helper = function(ai, "_get_custom_service")
    guard = find([n for n in helper.body if isinstance(n, ast.If)], "_service_target_is_composite")
    kind = find([n for n in helper.body if isinstance(n, ast.If)], "not_a_custom_service")
    tests = [P20 + "::test_custom_origin_preflight_before_sensitive_reads"]
    for suffix, source, selected in [
        ("missing", replace(ai, guard), tests),
        ("late-kind", moved(ai, guard, kind), [PARENT + "::test_ai_stock_tools_parent_composite_refused"]),
        ("overstrict", expr(ai, guard.test, "True"), tests),
        ("local-marker-only", expr(ai, guard.test, 'row_is_composite(target.get("custom") or target.get("config"))'), tests),
    ]:
        yield result("P20-custom-helper-" + suffix, "ai_support.py", source, selected, "Shared owned target classification before noncustom/test/duration/history/server/name/user reads")
    for name, after_text in [("_tool_get_service_history", "rows ="),
                             ("_tool_request_toggle_service_enabled", "_read_server"),
                             ("_tool_request_rename_service", "current_label, final_name, taken"),
                             ("_tool_request_regenerate_service_access", "_read_server"),
                             ("_tool_request_transfer_service", "target_user =")]:
        source = replace(ai, guard)
        fn = function(source, name)
        after = find([n for n in fn.body if isinstance(n, ast.Assign)], after_text)
        late = '    if service_is_composite(db, "custom", cc["id"], row=cc):\n        return {"ok": False, "reason": "composite_unsupported"}\n'
        lines = source.splitlines(True)
        lines[after.end_lineno:after.end_lineno] = [late]
        yield result("P20-custom-late-" + name.removeprefix("_tool_"), "ai_support.py", "".join(lines), tests, "A sanitized late refusal cannot excuse sensitive history/server/name/user reads")

    fn = function(ai, "_tool_request_delete_service")
    guard = find([n for n in fn.body if isinstance(n, ast.If)], "_service_target_is_composite")
    tests = [P20 + "::test_null_forward_bank_origin_preflight", P20 + "::test_custom_origin_preflight_before_sensitive_reads"]
    for suffix, source in [("missing", replace(ai, guard)), ("late", moved(ai, guard, fn.body[-1])),
                           ("overstrict", expr(ai, guard.test, "True")),
                           ("local-marker-only", expr(ai, guard.test, 'row_is_composite(target.get("custom") or target.get("config"))'))]:
        yield result("P20-delete-tool-" + suffix, "ai_support.py", source, tests, "Independent delete tool refuses typed/reverse targets before actionable success; legacy allowed")

    entries = [("renewal", "_ai_finalize_wallet_renewal", "db.get_wallet_credit", [P20 + "::test_telegram_renewal_preflight_before_rate_and_wallet_reads"]),
               ("autorenew", "_ai_toggle_auto_renew", "db.set_custom_config_auto_renew", [MUTATE]),
               ("enabled", "_ai_toggle_service_enabled", "db.set_custom_config_enabled", [MUTATE]),
               ("rename", "_ai_rename_service", "db.rename_custom_config", [MUTATE])]
    for short, name, late_text, tests in entries:
        fn = function(hs, name)
        guard = find([n for n in fn.body if isinstance(n, ast.Expr)], "_require_non_composite_my_orders_item")
        after = find([n for n in fn.body if isinstance(n, (ast.Assign, ast.Expr))], late_text)
        for suffix, source, selected in [
            ("missing", replace(hs, guard), tests),
            ("late", moved(hs, guard, after), tests),
            ("overstrict", replace(hs, guard, " " * guard.col_offset + 'raise ValueError("composite_unsupported")\n'), tests),
            ("local-marker-only", replace(hs, guard, " " * guard.col_offset + 'if row_is_composite(item.get("custom") or item.get("config")):\n' + " " * (guard.col_offset + 4) + 'raise ValueError("composite_unsupported")\n'), [TPARENT + "::test_ai_dispatch_custom_parent_composite_refused", TPARENT + "::test_ai_dispatch_bank_parent_composite_refused"]),
        ]:
            yield result("P20-dispatch-" + short + "-" + suffix, "handlers_user.py", source, selected, "Independent typed-parent Telegram admission before rates/wallet/provider/DB/history/UI")
    fn = function(hs, "_ai_finalize_wallet_renewal")
    guard = find([n for n in ast.walk(fn) if isinstance(n, ast.If) and "row_is_composite" in ast.unparse(n.test)], "row_is_composite")
    wallet_read = find([n for n in fn.body if isinstance(n, ast.Assign)], "db.get_wallet_credit")
    tests = [P20 + "::test_telegram_renewal_preflight_before_rate_and_wallet_reads"]
    for suffix, source in [("missing", replace(hs, guard)),
                           ("late", moved(hs, guard, wallet_read, 'if mode == "full"')),
                           ("overstrict", expr(hs, guard.test, "True"))]:
        yield result("P20-dispatch-sku-" + suffix, "handlers_user.py", source, tests, "Telegram full renewal independently guards selected SKU before wallet/debit/order/provider")
