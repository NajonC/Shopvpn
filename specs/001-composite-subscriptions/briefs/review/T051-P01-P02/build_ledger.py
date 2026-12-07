"""Attach remaining implementation tasks to exact inherited failure IDs.

The raw reason remains in offline-failures.json. Mixed shared-entry families keep
both upstream tasks explicitly rather than inventing a single ownership choice.
This routing is a handoff aid, not evidence that a future guard is implemented.
"""
from pathlib import Path
import collections
import hashlib
import json

HERE = Path(__file__).resolve().parent
WORKER_FILES = {
    "test_composite_auto_renewal_guards", "test_composite_reminder_guards",
    "test_composite_stock_guards", "test_composite_stock_alert_direct_sql",
    "test_composite_t051_auto_renewal_native_sql", "test_composite_t051_reminder_connect_native_sql",
}
MIXED_FILES = {
    "test_composite_cancel_trial_entry", "test_composite_catalog_coupon_continuations",
    "test_composite_reseller_fixed_callers", "test_composite_reseller_request_callers",
    "test_composite_selected_custom_callbacks", "test_composite_hardening_toctou_diagnostics_referral",
    "test_composite_renewal_origin_and_webhook_guards", "test_composite_provider_multiitem_request_text",
    "test_composite_typed_order_receipt_delivery", "test_composite_polymorphic_test_source_guards",
}
MINI_HELPERS = {
    "test_composite_custom_reseller", "test_composite_direct_reseller", "test_composite_generic_reseller",
    "test_composite_custom_completion_upstream", "test_composite_custom_return_terminal",
    "test_composite_custom_return_upstream", "test_composite_custom_webhook_terminal",
    "test_composite_custom_webhook_terminal_amount", "test_composite_custom_webhook_upstream",
    "test_composite_dedicated_fulfillment", "test_composite_dedicated_preparation",
    "test_composite_dedicated_request_discriminator", "test_composite_dedicated_selectors",
    "test_composite_telegram_service_and_ai_parent_guards", "test_composite_selected_service_reads",
    "test_composite_selected_service_mutations", "test_composite_selected_service_transfer_renewal",
    "test_composite_provider_callbacks_later", "test_composite_noapay_webhook_upstream",
    "test_composite_sms_webhook_upstream", "test_composite_selected_signed_invoices",
    "test_composite_selected_signed_webhooks", "test_composite_selected_card_webhooks",
}


def main():
    failures = json.loads((HERE / "offline-failures.json").read_text())
    changes = json.loads((HERE / "reviewed-reason-changes.json").read_text())
    tasks = {}
    for key in failures:
        module, name = key.split("::", 1)
        file = module.rsplit(".", 1)[-1]
        if file in WORKER_FILES:
            assigned = ["T051"]
        elif key in changes:
            assigned = [changes[key]["task"]]
        elif file in MIXED_FILES:
            assigned = ["T052", "T053"]
        elif file.startswith(("test_composite_miniapp_", "test_composite_ai_")) or file in MINI_HELPERS:
            assigned = ["T053"]
        elif file.startswith(("test_composite_telegram_custom_", "test_composite_telegram_renewal_", "test_composite_telegram_service_", "test_composite_telegram_transfer_", "test_composite_telegram_rename_", "test_composite_telegram_autorenew_", "test_composite_telegram_toggle_renew_")):
            assigned = ["T053"]
        elif "test_miniapp_" in name or "test_ai_" in name:
            assigned = ["T053"]
        else:
            assigned = ["T052"]
        tasks[key] = assigned
    counts = collections.Counter("/".join(v) for v in tasks.values())
    assert len(tasks) == 5973 and counts["T051"] == 116
    (HERE / "remaining-task-map.json").write_text(json.dumps(tasks, indent=2) + "\n")
    resolved = json.loads((HERE / "resolved-failures.json").read_text())
    resolved_why = {
        k: {"task": "T051", "packet": "P02", "why": "Direct execute_renewal now refuses explicit order/owned target/product or current-owner originating purchase before provider acquisition/expiry write; test assertions and all legacy controls preserved."}
        for k in resolved
    }
    assert len(resolved_why) == 14
    (HERE / "resolved-task-map.json").write_text(json.dumps(resolved_why, indent=2) + "\n")
    (HERE / "remaining-task-summary.json").write_text(json.dumps({
        "remaining": len(tasks), "by_task_scope": dict(counts),
        "reasons": "offline-failures.json", "exact_ids_and_tasks": "remaining-task-map.json",
        "resolved": "resolved-failures.json", "resolved_why": "resolved-task-map.json",
        "reviewed_reason_changes": "reviewed-reason-changes.json", "changed_reason_count": len(changes),
        "routing_note": "Task assignments name the tested entry point; explicitly mixed families retain T052/T053 together. All116 existing T051 failures are workers/stock-alert helper, pending P03/P04. New real-transfer native-worker coverage still required in those packets.",
        "failure_ledger_sha256": hashlib.sha256((HERE / "offline-failures.json").read_bytes()).hexdigest(),
    }, indent=2) + "\n")
    print(json.dumps({"remaining": len(tasks), "by_task_scope": dict(counts), "resolved": len(resolved_why)}))


if __name__ == "__main__":
    main()
