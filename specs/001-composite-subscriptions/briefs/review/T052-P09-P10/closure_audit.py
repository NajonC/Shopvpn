"""Explicit ID-by-ID task disposition, retaining every historical label and reason."""
from pathlib import Path
import ast
import collections
import hashlib
import json
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
DEDICATED = {
    "continue": "reseller_request_continue", "token": "reseller_request_bot_token",
    "owner_self": "reseller_request_owner_id", "owner_external": "reseller_request_owner_id",
    "selfok": "reseller_request_owner_id_confirmed", "externalok": "reseller_request_owner_confirm_external",
    "externalno": "reseller_request_owner_reject_external",
}


def source_functions(path):
    text = (ROOT / path).read_text()
    tree = ast.parse(text)
    return {n.name: {"path": path, "function": n.name, "line": n.lineno,
                     "source_sha256": hashlib.sha256(ast.get_source_segment(text, n).encode()).hexdigest()}
            for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def main():
    failures = json.loads((HERE / "offline-failures.json").read_text())
    prior = json.loads((HERE.with_name("T052-P07-P08") / "remaining-task-map.json").read_text())
    indexes = {p: source_functions(p) for p in ["handlers_user.py", "miniapp/server.py", "ai_support.py"]}
    audit, extra, boundary = {}, {}, {}
    for identity, reason in sorted(failures.items()):
        module, case = identity.split("::", 1)
        stem = module.split(".")[-1]
        test_path = module.replace(".", "/") + ".py"
        source = (ROOT / test_path).read_text()
        tests = {n.name: n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        test = tests[case.split("[", 1)[0]]
        owner, functions, scope = "T053", [], ""
        if "test_composite_dedicated_" in module:
            path = "handlers_user.py"
            selected = next((name for name in DEDICATED if case.endswith("-" + name + "]")), None)
            functions = [DEDICATED[selected]] if selected else ["_finalize_dedicated_bot_reseller"]
            owner = "T052/T053"
            scope = "Unresolved overlap: actual main-Telegram resumed reseller caller or legacy provisioning claim/registration/fixed-credit grant. T052 legacy fulfillment obligation is not proven closed. Historical T053 owner from post-B06-corrective-plan.json is preserved; no T053 implementation performed. Batch6 guards these bounded callers."
        elif ("test_composite_telegram_service_destruction::" in identity and "[delete_" in case) or (
            "test_composite_telegram_service_and_ai_parent_guards::test_service_" in identity and "[delete_" in case):
            path = "handlers_user.py"
            functions = ["cb_my_orders_delete_ask" if "[delete_ask-" in case else "cb_my_orders_delete_confirm"]
            owner = "T052/T053"
            scope = "Unresolved overlap: actual main-Telegram legacy deletion/confirmation, including owned bank/custom/test originating purchases and disabled/hidden bank configs. T052 explicitly names legacy deletion; preserve historical T053 label and carry exact guard work to Batch6."
        elif stem == "test_composite_telegram_inline_stock_alerts":
            path, functions = "handlers_user.py", ["_ai_finalize_wallet_purchase"]
            scope = "Pure T053 AI purchase shortcut, explicitly excluded by batch5 authorization; historical T052 label is a caller-ownership mismatch."
        elif stem == "test_composite_invoice_entry_effects":
            path, functions = "miniapp/server.py", ["api_nowpayments_ipn"]
            scope = "Pure T053 signed Mini App NowPayments IPN before metadata merge; historical T052 label retained and explicitly disposed by actual caller."
        elif stem == "test_composite_reseller_supply_native_guards":
            path, functions = "miniapp/server.py", ["api_reseller_overview"]
            scope = "Pure T053 /api/reseller/overview; both native retained-inventory IDs call this Mini App route, not the accepted Telegram inventory caller."
        elif stem == "test_composite_reseller_settlement_later":
            path, functions = "miniapp/server.py", ["_complete_reseller_gateway_payment"]
            scope = "Pure T053 Mini App settlement helper; all miniapp/server.py edits explicitly excluded. Historical T052 label retained."
        elif stem == "test_composite_settlement_wrappers_later":
            path = "miniapp/server.py"
            functions = ["_complete_custom_gateway_payment" if "later-custom" in case else "_complete_generic_gateway_payment"]
            scope = "Pure T053 Mini App settlement wrapper; actual function is in excluded miniapp/server.py. Historical T052 label retained."
        elif stem.startswith("test_composite_telegram_"):
            path = "handlers_user.py"
            scope = "T053 unsupported selected service/custom/add-on/renewal/automatic-renewal/transfer/rename/AI shortcut admission remains outside P09/P10. Supported purchase, receipt/status, list, reseller/payment/cancel/trial families were separately verified; no inferred completion of this entry point."
        elif stem.startswith("test_composite_ai_"):
            path = "ai_support.py"
            scope = "Pure T053 unsupported AI shortcut or parent resolution/disclosure; ai_support.py unchanged and AI handler bodies unchanged."
        else:
            path = "miniapp/server.py"
            scope = "Pure T053 Mini App signed endpoint, provider callback/settlement or unsupported retrieval/mutation/test surface; caller file excluded and unchanged. Shared historical labels do not make the remaining Mini App caller T052."
        if not functions:
            symbols = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]+", source))
            functions = sorted(symbols & indexes[path].keys())
        proofs = [indexes[path][name] for name in functions]
        row = {"historical_tasks": prior[identity], "audited_tasks": owner.split("/"),
               "failure_reason": reason, "test": {"path": test_path, "function": test.name, "line": test.lineno,
               "source_sha256": hashlib.sha256(ast.get_source_segment(source, test).encode()).hexdigest()},
               "caller_path": path, "caller_candidates": proofs, "disposition": scope}
        audit[identity] = row
        if owner == "T052/T053":
            extra[identity] = row
        if prior[identity] == ["T052"]:
            boundary[identity] = row
    assert len(audit) == 1652 and len(extra) == 53 and len(boundary) == 15
    assert collections.Counter(row["caller_path"] for row in boundary.values()) == {"handlers_user.py": 8, "miniapp/server.py": 7}
    assert all(row["caller_candidates"] for row in boundary.values())
    assert all(row["audited_tasks"] == ["T053"] for row in boundary.values())
    assert all(row["historical_tasks"] == ["T053"] for row in extra.values())
    assert sum("dedicated_" in k for k in extra) == 25
    assert sum("telegram_service_destruction::" in k for k in extra) == 12
    assert sum("telegram_service_and_ai_parent_guards::" in k for k in extra) == 16
    for path in ["miniapp/server.py", "ai_support.py", "admin_panel/server.py"]:
        assert (ROOT / path).read_bytes() == subprocess.check_output(["git", "show", "004f57fe:" + path], cwd=ROOT)
    (HERE / "remaining-task-map.json").write_text(json.dumps({k: prior[k] for k in sorted(failures)}, indent=2) + "\n")
    (HERE / "audited-task-map.json").write_text(json.dumps({k: v["audited_tasks"] for k, v in audit.items()}, indent=2) + "\n")
    (HERE / "T052-remaining-callers.json").write_text(json.dumps(extra, indent=2) + "\n")
    (HERE / "historical-T052-boundary-dispositions.json").write_text(json.dumps(boundary, indent=2) + "\n")
    result = {"checked_failure_ids": len(audit), "unclassified_or_ignored_ids": 0,
              "historical_counts": dict(collections.Counter("/".join(prior[k]) for k in failures)),
              "audited_counts": dict(collections.Counter("/".join(v["audited_tasks"]) for v in audit.values())),
              "remaining_T052_obligation_ids": len(extra), "dedicated_fulfillment_and_preparation": 25,
              "telegram_deletion": 28, "historical_T052_boundary_ids_all_explicitly_T053": 15,
              "T052_checkbox": "[ ]", "terminal_marker": "BATCH_COMPLETE + T052_REMAINING",
              "note": "Historical labels remain unchanged in remaining-task-map.json. Audited mapping adds53 conservative T052 fulfillment/deletion overlaps and explicitly assigns117 historical T052/shared MiniApp/AI cases to their excluded T053 callers; no silent relabel, drop or completion. T053 task untouched.",
              "failures": audit}
    (HERE / "T052-closure-audit.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "failures"}))


if __name__ == "__main__":
    main()
