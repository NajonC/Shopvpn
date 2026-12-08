"""Rule-based changes to real production guards, never a reference replacement."""
import ast
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = ["miniapp/server.py", "composite/identification.py"]
SERVER, IDENT = SOURCES


def function(source, name, old, new):
    node = next(n for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name)
    lines = source.splitlines(True)
    part = "".join(lines[node.lineno - 1:node.end_lineno])
    assert part.count(old) == 1, (name, old, part.count(old))
    return "".join(lines[:node.lineno - 1]) + part.replace(old, new, 1) + "".join(lines[node.end_lineno:])


def select(file, name, *contains):
    ids = json.loads((HERE / "review-test-nodeids.json").read_text())
    result = [n for n in ids if n.startswith("tests/integration/" + file + ".py::" + name) and all(c in n for c in contains)]
    assert result, (file, name, contains)
    return result


def variants(baseline):
    s, ident = baseline[SERVER], baseline[IDENT]
    trial = lambda *p: select("test_composite_miniapp_trial_guards", "test_composite_miniapp_trial_refused", *p)
    legacy_trial = lambda *p: select("test_composite_miniapp_trial_guards", "test_legacy_miniapp_trial_preserved", *p)
    custom = lambda *p: select("test_composite_t053_p03_custom_admission", "test_custom_purchase_admission", *p)
    mutation = lambda *p: select("test_composite_miniapp_mutation_guards", "test_composite_miniapp_mutation_refused", *p)
    legacy_mutation = lambda *p: select("test_composite_miniapp_mutation_guards", "test_legacy_miniapp_mutation_preserved", *p)
    renewal = lambda *p: select("test_composite_miniapp_renewal_guards", "test_composite_miniapp_renewal_refused", *p)
    legacy_renewal = lambda *p: select("test_composite_miniapp_renewal_guards", "test_legacy_miniapp_renewal_preserved", *p)
    bank = lambda *p: select("test_composite_miniapp_bank_delete", "test_bank_delete", *p)
    reverse = lambda *p: select("test_composite_miniapp_gets_and_reverse_delete", "test_miniapp_bank_delete_reverse_order_and_bank_product_refused", *p)
    typed = lambda *p: select("test_composite_t053_p04_typed_mutations", "test_typed_test_mutation_admission", *p)
    scope = lambda *p: select("test_composite_t053_p04_typed_mutations", "test_renewal_selection_scope", *p)

    # Replace admission dependency only: real handler rechecks still refuse, but
    # the first auth UPSERT has happened and the relevant assertion must kill it.
    routes = [
        ("api_delete_custom_config", "_require_delete_custom_config_user", "get_verified_user", mutation("delete-order-dict")),
        ("api_create_custom_config", "_require_custom_config_create_user", "require_joined", custom("composite-")),
        ("api_test_config_status", "_require_test_config_status_user", "get_verified_user", trial("status_plan-plan-dict")),
        ("api_test_config_claim", "_require_test_config_claim_user", "require_joined", trial("claim_explicit-plan-dict")),
        ("api_delete_order_config", "_require_delete_order_config_user", "get_verified_user", reverse("reverse_order_marked")),
        ("api_custom_config_renewal_full_plans", "_require_renewal_full_plans_user", "get_verified_user", renewal("plans-selected", "dict")),
        ("api_custom_config_renew_full", "_require_renew_full_user", "get_verified_user", renewal("checkout-selected", "dict")),
    ]
    for op in ["toggle", "rename", "auto_renew", "transfer", "cut_access"]:
        routes.append(("api_custom_config_" + op, "_require_owned_custom_config_user", "get_verified_user", mutation(op.replace("_", "-") + "-order-dict")))
    for name, before, after, targets in routes:
        yield "late-" + name, SERVER, function(s, name, "Depends(" + before + ")", "Depends(" + after + ")"), targets

    # Erase discriminator fields from the actual Pydantic models.
    for name, targets in [
        ("CustomConfigPurchase", custom("composite-")),
        ("TestConfigClaim", trial("claim_stock-request-dict")),
        ("RenewFullBody", renewal("checkout-request", "dict")),
    ]:
        yield "missing-model-marker-" + name, SERVER, function(s, name, "    service_kind: Optional[str] = None", "    # Mutant: incoming marker discarded"), targets

    # Missing predicate and over-strict predicate in the common explicit marker guard.
    check = 'if row_is_composite({"service_kind": getattr(payload, "service_kind", None)}):'
    yield "missing-explicit-request-marker", SERVER, function(s, "_reject_composite_service_kind", check, "if False:"), custom("composite-") + trial("claim_stock-request-dict") + renewal("checkout-request", "dict")
    yield "overstrict-omitted-request-marker", SERVER, function(s, "_reject_composite_service_kind", check, 'if getattr(payload, "service_kind", None) != "legacy":'), custom("None-")
    yield "overstrict-legacy-request-marker", SERVER, function(s, "_reject_composite_service_kind", check, 'if getattr(payload, "service_kind", None) is not None:'), custom("legacy-")
    yield "late-reseller-credit-admission", SERVER, function(s, "_require_custom_config_create_user", "    _reject_composite_service_kind(body)", "    if not body.use_credit:\n        _reject_composite_service_kind(body)"), custom("composite-reseller-")

    # Trial status's three independent data sources and selected claim plan.
    for label, predicate, targets in [
        ("retained-custom", 'if service_is_composite(db, "custom", row["id"], row=row):', trial("status_custom-custom-dict") + select("test_composite_polymorphic_test_source_guards", "test_miniapp_test_config_status_inactive_composite_plan_refused", "used_inactive")),
        ("retained-stock", "if legacy and row_is_composite(legacy):", trial("status_stock-stock-dict")),
        ("active-plan", "if row_is_composite(p):", trial("status_plan-plan-dict")),
    ]:
        yield "missing-status-" + label, SERVER, function(s, "_select_legacy_test_config_status", predicate, "if False:"), targets
    yield "missing-selected-trial-plan", SERVER, function(s, "_select_legacy_test_config_claim", "if plan and row_is_composite(plan):", "if False:"), trial("claim_explicit-plan-dict") + trial("claim_implicit-plan-dict")
    yield "overstrict-retained-trial", SERVER, function(s, "_select_legacy_test_config_status", 'if service_is_composite(db, "custom", row["id"], row=row):', "if True:"), legacy_trial("status_custom")
    yield "overstrict-trial-catalog", SERVER, function(s, "_select_legacy_test_config_status", "if row_is_composite(p):", "if True:"), legacy_trial("status_plan")
    yield "overstrict-explicit-trial-selection", SERVER, function(s, "_select_legacy_test_config_claim", "if plan and row_is_composite(plan):", "if any(row_is_composite(p) for p in plans):"), legacy_trial("claim_explicit-True")

    # Shared custom-service classifier boundary is used by all custom mutations.
    custom_check = 'if cc and service_is_composite(db, "custom", cc["id"], row=cc):'
    yield "missing-owned-custom-service-guard", SERVER, function(s, "_select_legacy_custom_config_owned", custom_check, "if False:"), mutation("custom-dict") + typed("origin-")
    yield "overstrict-owned-custom-service", SERVER, function(s, "_select_legacy_custom_config_owned", custom_check, "if cc:"), legacy_mutation("delete-") + legacy_mutation("toggle-")
    yield "missing-bank-service-guard", SERVER, function(s, "_select_legacy_bank_config_owned", 'if service_is_composite(db, "config", config_id, row=cfg):', "if False:"), bank("config") + reverse("reverse_order_marked")
    yield "overstrict-native-bank", SERVER, function(s, "_select_legacy_bank_config_owned", 'if service_is_composite(db, "config", config_id, row=cfg):', "if True:"), select("test_composite_miniapp_bank_delete", "test_native_bank_delete")
    yield "disclose-foreign-bank-composite", SERVER, function(s, "_select_legacy_bank_config_owned", 'if not cfg or cfg["assigned_user_id"] != tg_id:', "if not cfg:"), select("test_composite_miniapp_bank_delete", "test_bank_foreign_selection")

    # Renewal request/selected-offer/catalog guards, including relevant selection only.
    yield "missing-renewal-offer-marker", SERVER, function(s, "_select_legacy_renewal_full_products", "if row_is_composite(p):", "if False:"), renewal("plans-selected", "dict")
    yield "overstrict-renewal-offer-marker", SERVER, function(s, "_select_legacy_renewal_full_products", "if row_is_composite(p):", "if True:"), legacy_renewal("plans-")
    yield "missing-selected-renewal-product", SERVER, function(s, "_reject_composite_product", "if row_is_composite(product):", "if False:"), renewal("checkout-selected", "dict")
    for label, old, new, targets in [
        ("inactive", 'p["is_auto_provision"] and p["is_active"] and p["provision_server_id"] == cc["panel_server_id"]', 'p["is_auto_provision"] and p["provision_server_id"] == cc["panel_server_id"]', scope("inactive_offer")),
        ("off-panel", 'p["is_auto_provision"] and p["is_active"] and p["provision_server_id"] == cc["panel_server_id"]', 'p["is_auto_provision"] and p["is_active"]', scope("off_panel_offer")),
    ]:
        yield "overstrict-catalog-scope-" + label, SERVER, function(s, "_select_legacy_renewal_full_products", old, new), targets
    yield "overstrict-unselected-renewal-offer", SERVER, function(s, "_require_renew_full_user", "        _reject_composite_product(db, body.product_id)", "        _select_legacy_renewal_full_products(db, cc)\n        _reject_composite_product(db, body.product_id)"), scope("unselected_offer")

    # Mutate the real shared identification rules. Numeric namespace collisions
    # and foreign reverse links must protect both under- and over-classification.
    yield "missing-bank-own-product-proof", IDENT, function(ident, "_config_is_composite", 'if product_id and row_is_composite(_fetch_by_id(db, conn, "products", product_id)):', "if False:"), reverse("null_order_id_bank_product_marked")
    yield "missing-forward-bank-origin", IDENT, function(ident, "_config_is_composite", "if order_id is not None and order_id not in visited_order_ids:", "if False:"), bank("order")
    yield "missing-reverse-bank-origin", IDENT, function(ident, "_config_is_composite", "reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)", "reverse_orders = []"), reverse("null_order_id_reverse_order_marked") + reverse("null_order_id_reverse_order_product_marked")
    yield "overstrict-foreign-reverse-origin", IDENT, function(ident, "_matching_order_is_composite", 'if _row_get(order, "user_id") != expected_owner_id:', "if False:"), select("test_composite_t053_p04_typed_mutations", "test_foreign_reverse_order_does_not_mark_owned_bank")
    yield "wrong-test-source-namespace", IDENT, function(ident, "_custom_is_composite", 'table = "test_config_plans" if source == "test" else "custom_config_products"', 'table = "custom_config_products"'), typed("plan-") + typed("legacy_test-")
    yield "wrong-custom-source-namespace", IDENT, function(ident, "_custom_is_composite", 'table = "test_config_plans" if source == "test" else "custom_config_products"', 'table = "test_config_plans"'), select("test_composite_selected_service_mutations", "test_selected_mutations", "toggle-composite") + select("test_composite_polymorphic_test_source_guards", "test_miniapp_polymorphic_test_source_numeric_collision_controls", "custom_collides_with_composite_testplan")
    yield "missing-custom-origin-purchase", IDENT, function(ident, "_custom_is_composite", 'order_id = _row_get(service, "order_id")', "order_id = None"), typed("origin-")
