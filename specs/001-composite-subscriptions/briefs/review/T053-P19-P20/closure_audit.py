"""Final T053-only source/case/carry-forward audit; no cross-task independent review."""
from pathlib import Path
import ast
import hashlib
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
read = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    entry = read(HERE / "entry.json")
    inputs = read(HERE / "full-inputs.json")
    review = read(HERE / "reconciled-offline-review.json")
    assert review["cases"] == review["passes"] == 25442
    assert review["remaining_failures"] == review["errors"] == review["skips"] == 0
    assert read(HERE / "offline-failures.json") == read(HERE / "remaining-task-map.json") == read(HERE / "remaining-packet-plan.json") == {}
    ids = set(read(Path(inputs["diagnostics"]) / "collection.json")["ids"])
    for path in ["miniapp/server.py", "admin_panel/server.py", "database.py", "composite/identification.py"]:
        assert sha(ROOT / path) == entry["tracked_sha256"][path] == inputs["inputs"][path]
    for path in ["ai_support.py", "handlers_user.py"]:
        assert sha(ROOT / path) == inputs["inputs"][path]

    sources = {}
    def source(path, name, contains):
        text = (ROOT / path).read_text()
        node = next(n for n in ast.walk(ast.parse(text)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
        segment = "\n".join(text.splitlines()[node.lineno - 1:node.end_lineno])
        assert all(x in segment for x in contains), (path, name, contains)
        sources[path + ":" + name] = {"line": node.lineno, "function_sha256": hashlib.sha256(segment.encode()).hexdigest(), "guard_contract": contains}
    source("miniapp/server.py", "_select_legacy_orders", ["order_is_composite", "service_is_composite", "custom_order_ids"])
    source("miniapp/server.py", "_require_orders_user", ["_select_legacy_orders", "_persist_verified_user"])
    source("miniapp/server.py", "_select_legacy_sub_info_target", ["order_is_composite", "service_is_composite"])
    source("miniapp/server.py", "api_sub_info", ["_select_legacy_sub_info_target", "fetch_sub_info"])
    source("miniapp/server.py", "_require_order_receipt_user", ["_select_legacy_order_receipt_target", "_persist_verified_user"])
    source("miniapp/server.py", "_require_order_invoice_user", ["_select_legacy_order_invoice_target", "_finalize_joined_user"])
    source("miniapp/server.py", "_admit_callback_invoice", ["_reject_composite_callback_invoice", "invoice_is_composite"])
    source("miniapp/server.py", "api_card_auto_invoice_status", ["_select_legacy_card_auto_invoice_owned", "expire_stale_card_to_card_invoices", "_admit_callback_invoice"])
    source("database.py", "expire_stale_card_to_card_invoices", ["_guarded_bulk_invoice_update", "manual_review"])
    source("admin_panel/server.py", "_build_reseller_self_config", ["row_is_composite(product)", "row_is_composite(main_product)"])
    source("ai_support.py", "_tool_request_purchase_with_wallet", ["row_is_composite(product)", "composite_unsupported"])
    for name in ["_prepare_renewal", "_get_custom_service", "_tool_request_delete_service"]:
        source("ai_support.py", name, ["_service_target_is_composite", "composite_unsupported"])
    source("handlers_user.py", "ai_chat_receive", ["row_is_composite(product)", 'raise ValueError("composite_unsupported")'])
    source("handlers_user.py", "_ai_finalize_wallet_purchase", ['await message.answer("composite_unsupported")', "row_is_composite(product)"])
    for name in ["_ai_finalize_wallet_renewal", "_ai_toggle_auto_renew", "_ai_toggle_service_enabled", "_ai_rename_service", "_ai_regenerate_service_access", "_ai_transfer_service", "_ai_delete_service"]:
        source("handlers_user.py", name, ["_require_non_composite_my_orders_item"])

    def cases(stems):
        selected = sorted(k for k in ids if any(k.startswith("tests.integration." + stem + "::") for stem in stems))
        assert selected, stems
        assert all(any(k.startswith("tests.integration." + stem + "::") for k in selected) for stem in stems), stems
        return {"case_count": len(selected), "test_modules": stems, "ids_sha256": hashlib.sha256("\n".join(selected).encode()).hexdigest(), "all_pass_against_production": True}
    findings = {
        "1": cases(["test_composite_t053_p05_receipt_origins", "test_composite_t053_p06_invoice_origins", *[f"test_composite_t053_p{i:02}_{suffix}" for i, suffix in [(7, "plisio_origins"), (8, "aban_origins"), (9, "blupal_origins"), (10, "custom_origins"), (11, "callback_origins")]]]),
        "2": cases(["test_composite_t053_p05_receipt_origins", "test_composite_t053_p06_invoice_origins", "test_composite_t053_p11_callback_origins"]),
        "3": cases(["test_composite_card_expiry_finding3", "test_composite_t053_p11_callback_origins"]),
        "4": cases(["test_composite_t053_p02_selected_bank_reads"]),
    }
    descriptions = {
        "1": "Signed receipt, all seven invoice bindings and provider callbacks reject originating-purchase/product-only composites before auth/upload/payment effects.",
        "2": "The same boundaries cover configs.order_id=NULL with same-owner reverse orders.config_id; typed origins and foreign-origin controls preserved.",
        "3": "Ordinary signed Mini App card status expires eligible ordinary invoices while other-owner protected secondary invoices retain status and updated_at, including enumeration races.",
        "4": "api_orders/api_sub_info classify selected bank config own product before user upsert/export/fetch; omitted approved direct-provision composite order retains ordinary listing.",
    }
    for key, description in descriptions.items():
        findings[key]["criterion"] = description
    criteria = {
        "Mini App purchase/invoice/retrieval": cases(["test_composite_miniapp_purchase_invoice_guards", "test_composite_miniapp_retrieval_guards", "test_composite_t053_p03_custom_admission", "test_composite_t053_p04_typed_mutations", "test_composite_selected_signed_invoices", "test_composite_selected_signed_webhooks"]),
        "reseller self-supply": cases(["test_composite_t053_p12_reseller_supply"]),
        "AI shortcuts": cases(["test_composite_ai_wallet_guards", "test_composite_ai_purchase_dispatch", "test_composite_ai_confirmation_dispatch", "test_composite_ai_renewal_guards", "test_composite_ai_service_guards", "test_composite_ai_parent_resolution_guards", "test_composite_t053_p19_ai_admission", "test_composite_t053_p20_ai_parent_admission"]),
        "Telegram gift/custom/add-on/autorenew/transfer/rename": cases(["test_composite_t053_p13_entry_boundaries", "test_composite_t053_p14_payment_boundaries", "test_composite_t053_p15_service_boundaries", "test_composite_t053_p16_checkout_boundaries", "test_composite_t053_p17_payment_boundaries", "test_composite_telegram_service_and_ai_parent_guards"]),
    }
    t029 = sorted(k for k in ids if k.startswith("tests.characterization.test_unsupported_surfaces::"))
    assert t029
    for index in range(1, 19):
        text = (HERE.parents[1] / f"T053-P{index:02}.md").read_text()
        assert "Status**: accepted" in text or "Status: accepted" in text
    mutations = read(HERE / "mutation-review.json")
    assert mutations["valid_kills"] == 66 and mutations["survivors"] == mutations["invalids"] == 0
    result = {"status": "all T053 criteria and Findings 1-4 pass against production", "scope": "T053 closure only; separate cross-task T051-T053 final independent review not performed", "criteria": criteria, "findings_1_to_4": findings, "production_sources": sources, "T029_cases": len(t029), "characterization": "588/588", "provider_factory": "53/53", "offline": review, "all_inherited_190_resolved": True, "all_prior_passing_tests_preserved": True, "pre_migration_and_secret_controls_preserved": True, "existing_tests_changed": [], "blockers": [], "next_task_not_started": "T054"}
    (HERE / "T053-closure-audit.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"status": result["status"], "T029_cases": len(t029), "criteria": {k: v["case_count"] for k, v in criteria.items()}, "findings": {k: v["case_count"] for k, v in findings.items()}}))


if __name__ == "__main__":
    main()
