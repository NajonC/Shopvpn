"""T051 production mutations adapted from T050-CG-P01/P13 plans.

Every variant starts from the actual unmodified implementation. Targeted tests
include refusals and ordinary controls; no reference implementation is supplied.
"""
import ast

IDENTITY = "composite/identification.py"
ENGINE = "renewal_engine.py"
HELPER_TEST = "tests/integration/test_composite_identification.py"
DIRECT_TEST = "tests/integration/test_composite_direct_renewal_identification.py"


def once(source, before, after):
    assert source.count(before) == 1, (before, source.count(before))
    return source.replace(before, after)


def in_function(source, name, edit):
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(nodes) == 1, name
    n = nodes[0]
    lines = source.splitlines(keepends=True)
    return "".join(lines[:n.lineno - 1]) + edit("".join(lines[n.lineno - 1:n.end_lineno])) + "".join(lines[n.end_lineno:])


def variants(identity, engine):
    def helper(name, function, before, after, tests):
        return name, IDENTITY, in_function(identity, function, lambda s: once(s, before, after)), tests

    def guard(name, before, after, tests):
        return name, ENGINE, once(engine, before, after), tests

    h = lambda name: f"{HELPER_TEST}::{name}"
    d = lambda name: f"{DIRECT_TEST}::{name}"
    yield helper("row_marker_missing", "row_is_composite", "return isinstance(service_kind, str) and service_kind == COMPOSITE_SERVICE_KIND", "return False", [h("test_explicit_selected_row_marker")])
    yield helper("order_stock_product_missing", "order_is_composite", "return row_is_composite(db.get_product(product_id))", "return False", [h("test_order_product_namespace"), d("test_bank_refuses_before_extend[forward_product-dict]")])
    yield helper("order_custom_product_missing", "order_is_composite", "return row_is_composite(db.get_custom_config_product(custom_product_id))", "return False", [h("test_origin_custom_product")])
    yield helper("stock_direct_product_missing", "_config_is_composite", "if product_id is not None and row_is_composite(db.get_product(product_id)):", "if False:", [d("test_bank_refuses_before_extend[direct_product-dict]")])
    yield helper("stock_forward_order_missing", "_config_is_composite", "if order_id is not None:", "if False:", [d("test_bank_refuses_before_extend[forward_order-dict]")])
    yield helper("stock_reverse_order_missing", "_config_is_composite", '"SELECT * FROM orders WHERE config_id = ?"', '"SELECT * FROM orders WHERE config_id = ? AND 0"', [d("test_bank_refuses_before_extend[reverse_order-dict]"), d("test_bank_refuses_before_extend[reverse_product-dict]")])
    yield helper("current_owner_filter_missing", "_matching_order_is_composite", 'if _row_get(order, "user_id") != expected_owner_id:', "if False:", [h("test_forward_purchase_ownership"), h("test_real_transfer_uses_current_owner"), d("test_ordinary_renewal_is_permitted")])
    yield helper("unassigned_stock_ignored", "_matching_order_is_composite", "return allow_unowned and order_is_composite(db, order)", "return False", [h("test_unassigned_bank_keeps_linked_purchase"), h("test_reverse_bank_purchase_ownership")])
    yield helper("custom_origin_order_missing", "_custom_is_composite", "return _matching_order_is_composite(db, order_row, owner_id, allow_unowned=False)", "return False", [d("test_custom_refuses_before_provider[order]"), d("test_custom_refuses_before_provider[order_product]")])
    yield helper("custom_product_missing", "_custom_is_composite", "if row_is_composite(product):", "if False:", [d("test_custom_refuses_before_provider[custom_product]"), d("test_custom_refuses_before_provider[test_plan]")])
    yield helper("custom_test_wrong_namespace", "_custom_is_composite", "db.get_test_config_plan(product_id)", "db.get_custom_config_product(product_id)", [h("test_direct_product_namespace"), d("test_custom_refuses_before_provider[test_plan]")])
    yield helper("custom_catalog_wrong_namespace", "_custom_is_composite", "else db.get_custom_config_product(product_id)", "else db.get_product(product_id)", [h("test_direct_product_namespace")])
    yield helper("selected_row_marker_ignored", "service_is_composite", "if row_is_composite(row):", "if False:", [h("test_explicit_selected_row_marker")])
    yield helper("all_services_overstrict", "service_is_composite", "if service is None:\n        return False", "if service is not None:\n        return True\n    if service is None:\n        return False", [d("test_ordinary_renewal_is_permitted"), h("test_absent_and_unrelated_parents_preserve_legacy"), h("test_pre_migration_legacy")])
    yield helper("absent_service_overstrict", "service_is_composite", "if service is None:\n        return False", "if service is None:\n        return True", [h("test_absent_and_unrelated_parents_preserve_legacy")])
    yield helper("stock_wrong_table", "service_is_composite", 'db.get_config_by_id(service_id)\n        if kind == "config"', 'db.get_custom_config_by_id(service_id)\n        if kind == "config"', [h("test_forward_purchase_ownership"), h("test_direct_product_namespace")])
    yield helper("order_custom_wrong_namespace", "order_is_composite", "db.get_custom_config_product(custom_product_id)", "db.get_product(custom_product_id)", [h("test_order_product_namespace")])

    order_guard = "    if order_is_composite(db, order):\n        raise RenewalError(_COMPOSITE_RENEWAL_ERROR)\n"
    custom_guard = '        if service_is_composite(db, "custom", target_id, row=cc):\n            raise RenewalError(_COMPOSITE_RENEWAL_ERROR)\n'
    bank_guard = '        if cfg and cfg["assigned_user_id"] is not None and cfg["assigned_user_id"] == order["user_id"]:\n            if service_is_composite(db, "config", target_id, row=cfg):\n                raise RenewalError(_COMPOSITE_RENEWAL_ERROR)\n'
    yield guard("entry_order_guard_missing", order_guard, "", [d("test_bank_refuses_before_extend[row-dict]"), "tests/integration/test_composite_legacy_guards.py::test_composite_manual_renewal_refused_without_effects"])
    yield guard("custom_target_guard_missing", custom_guard, "", [d("test_custom_refuses_before_provider")])
    yield guard("stock_target_guard_missing", bank_guard, "", [d("test_bank_refuses_before_extend[reverse_order-dict]"), d("test_bank_refuses_before_extend[direct_product-dict]")])
    late_custom = once(engine, custom_guard, "")
    late_custom = once(late_custom, "            provider = get_provider(server)\n", "            provider = get_provider(server)\n" + custom_guard.replace("        ", "            ", 1).replace("\n            raise", "\n                raise"))
    yield "custom_guard_after_provider", ENGINE, late_custom, [d("test_custom_refuses_before_provider")]
    late_bank = once(engine, bank_guard, "")
    late_bank = once(late_bank, '        new_expiry = db.extend_pool_config_expiry(target_id, order["user_id"], add_days)\n', '        new_expiry = db.extend_pool_config_expiry(target_id, order["user_id"], add_days)\n' + bank_guard)
    yield "stock_guard_after_expiry", ENGINE, late_bank, [d("test_bank_refuses_before_extend[reverse_order-dict]")]
    yield guard("stock_ownership_before_classification_missing", '        if cfg and cfg["assigned_user_id"] is not None and cfg["assigned_user_id"] == order["user_id"]:', "        if cfg:", [d("test_foreign_composite_target_keeps_missing_error[config]")])
    yield guard("custom_ownership_missing", 'db.get_custom_config_owned(target_id, order["user_id"])', "db.get_custom_config_by_id(target_id)", [d("test_foreign_composite_target_keeps_missing_error[custom]")])

    # Validate applied edits and executable syntax before any subprocess.
