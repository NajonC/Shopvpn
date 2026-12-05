"""T050-CG-P03 scratch-only executable reference and 40 independent rule-based mutants."""
from __future__ import annotations

import ast

SOURCES = [
    "reseller_auto_provision.py",
    "database.py",
    "handlers_user.py",
    "miniapp/server.py",
]

SENS = "tests/integration/test_composite_reseller_supply_native_guards.py"
FSM = "tests/integration/test_composite_reseller_fixed_tier_fsm.py"


def edit(source: str, fn: str, old: str, new: str) -> str:
    nodes = [
        n
        for n in ast.walk(ast.parse(source))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn
    ]
    assert len(nodes) == 1, (fn, len(nodes))
    node = nodes[0]
    lines = source.splitlines(True)
    body = "".join(lines[node.lineno - 1 : node.end_lineno])
    assert body.count(old) == 1, (fn, old, body.count(old))
    return (
        "".join(lines[: node.lineno - 1])
        + body.replace(old, new, 1)
        + "".join(lines[node.end_lineno :])
    )


def _kind(expr: str) -> str:
    return f"({expr}['service_kind'] if {expr} is not None and 'service_kind' in {expr}.keys() else None)"


# ---------------------------------------------------------------------------
# Reference builders for each of the 4 source files
# ---------------------------------------------------------------------------

RAP_HELPER = """def _is_composite_row(row) -> bool:
    return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"


"""

RAP_AUTO_LOCAL_GUARD = """    if _is_composite_row(product):
        raise ProvisionError("Composite products are not supported for reseller auto-provisioning.")
    if order_id is not None and _is_composite_row(local_db.get_order(order_id)):
        raise ProvisionError("Composite orders are not supported for reseller auto-provisioning.")
"""

RAP_AUTO_MAIN_FIXED_GUARD = """        main_fixed_product = main_db.get_product(fixed_product_id)
        if _is_composite_row(main_fixed_product):
            raise ProvisionError("Composite products are not supported for reseller fixed-product supply.")
"""

RAP_TEST_GUARD = """    if _is_composite_row(plan):
        raise ProvisionError("Composite test plans are not supported for reseller test provisioning.")
"""

RAP_FIXED_GUARD = """    if _is_composite_row(product):
        raise ProvisionError("Composite products are not supported for reseller fixed-product supply.")
"""

DB_INV_OLD = """            return conn.execute(
                \"\"\"SELECT rpc.*, p.name, p.price, p.duration_days, p.description, p.is_active,
                          p.is_auto_provision, p.auto_provision_volume_gb, p.provision_server_id,
                          c.name AS category_name
                   FROM reseller_product_credit rpc
                   JOIN products p ON p.id=rpc.product_id
                   LEFT JOIN categories c ON c.id=p.category_id
                   WHERE rpc.reseller_id=? ORDER BY rpc.qty_remaining DESC, rpc.id\"\"\",
                (reseller_id,),
            ).fetchall()"""

DB_INV_REF = """            cols = {r["name"] for r in conn.execute("PRAGMA table_info(products)").fetchall()}
            sk_col = ", p.service_kind" if "service_kind" in cols else ""
            return conn.execute(
                f\"\"\"SELECT rpc.*, p.name, p.price, p.duration_days, p.description, p.is_active,
                          p.is_auto_provision, p.auto_provision_volume_gb, p.provision_server_id,
                          c.name AS category_name{sk_col}
                   FROM reseller_product_credit rpc
                   JOIN products p ON p.id=rpc.product_id
                   LEFT JOIN categories c ON c.id=p.category_id
                   WHERE rpc.reseller_id=? ORDER BY rpc.qty_remaining DESC, rpc.id\"\"\",
                (reseller_id,),
            ).fetchall()"""

HU_PANEL_GUARD = """        _excluded_composite = [r for r in inventory if int(r["qty_remaining"]) > 0 and "service_kind" in r.keys() and r["service_kind"] == "composite"]
        if _excluded_composite:
            logging.getLogger(__name__).warning("Excluded %d composite reseller inventory item(s) from reseller_panel_open.", len(_excluded_composite))
        inventory = [r for r in inventory if not ("service_kind" in r.keys() and r["service_kind"] == "composite")]
"""

HU_PICK_GUARD = """        if item is not None and "service_kind" in item.keys() and item["service_kind"] == "composite":
            raise ValueError("composite_unsupported")
"""

HU_FIXED_FULFILL_GUARD = """        selected = await asyncio.to_thread(reseller_backend.get_product, product_id)
        if selected is not None and "service_kind" in selected.keys() and selected["service_kind"] == "composite":
            raise ValueError("composite_unsupported")
"""

HU_AFTER_BASICS_GUARD = """        if tier["model"] == "fixed_product":
            _fixed_raw = await asyncio.to_thread(db.get_reseller_fixed_products)
            _fixed_legacy = [p for p in _fixed_raw if not ("service_kind" in p.keys() and p["service_kind"] == "composite")]
            if _fixed_raw and not _fixed_legacy:
                raise ValueError("composite_unsupported")
"""

HU_STEP_MODEL_GUARD = """            if options[0] == "fixed_product":
                _fixed_raw = await asyncio.to_thread(db.get_reseller_fixed_products)
                _fixed_legacy = [p for p in _fixed_raw if not ("service_kind" in p.keys() and p["service_kind"] == "composite")]
                if _fixed_raw and not _fixed_legacy:
                    raise ValueError("composite_unsupported")
"""

HU_SUPPLY_CB_GUARD = """        if supply_model == "fixed_product":
            _fixed_raw = await asyncio.to_thread(db.get_reseller_fixed_products)
            _fixed_legacy = [p for p in _fixed_raw if not ("service_kind" in p.keys() and p["service_kind"] == "composite")]
            if _fixed_raw and not _fixed_legacy:
                raise ValueError("composite_unsupported")
"""

HU_ASK_GUARD = """        original_products = products
        products = [p for p in products if not ("service_kind" in p.keys() and p["service_kind"] == "composite")]
        if original_products and not products:
            raise ValueError("composite_unsupported")
"""

HU_RESREQ_PRODUCT_GUARD = """        if product is not None and "service_kind" in product.keys() and product["service_kind"] == "composite":
            raise ValueError("composite_unsupported")
"""

HU_RESREQ_QTY_GUARD = """        stored = await state.get_data()
        selected = await asyncio.to_thread(db.get_product, stored["resreq_supply_product_id"]) if stored.get("resreq_supply_model") == "fixed_product" and stored.get("resreq_supply_product_id") else None
        if selected is not None and "service_kind" in selected.keys() and selected["service_kind"] == "composite":
            raise ValueError("composite_unsupported")
"""

HU_RESREQ_FINALIZE_GUARD = """        selected = await asyncio.to_thread(db.get_product, supply_product_id) if supply_model == "fixed_product" and supply_product_id else None
        if selected is not None and "service_kind" in selected.keys() and selected["service_kind"] == "composite":
            raise ValueError("composite_unsupported")
"""

HU_RESREQ_PAY_GUARD = """        selected = await asyncio.to_thread(db.get_product, req["supply_product_id"]) if req["supply_model"] == "fixed_product" and req["supply_product_id"] else None
        if ("service_kind" in req.keys() and req["service_kind"] == "composite") or (selected is not None and "service_kind" in selected.keys() and selected["service_kind"] == "composite"):
            raise ValueError("composite_unsupported")
"""

MINI_SELECT = """    operation = getattr(request.scope.get("endpoint"), "__name__", "")
"""

MINI_CAT_BLOCK = f"""    if operation == "api_catalog":
        selected = [p for category in tenant.db.get_categories(active_only=True) for p in tenant.db.get_products(category["id"], active_only=True)]
        if any({_kind("record")} == "composite" for record in selected):
            raise HTTPException(403, "composite_unsupported")
"""

MINI_QUOTE_BLOCK = f"""    if operation == "api_tier_quote":
        try:
            selected_id = int(request.query_params.get("product_id", ""))
        except (ValueError, TypeError):
            selected_id = None
        selected = [tenant.db.get_product(selected_id)] if selected_id is not None else []
        if any({_kind("record")} == "composite" for record in selected):
            raise HTTPException(403, "composite_unsupported")
"""

MINI_OVER_SELECT = """        rb = main_db.get_reseller_bot_by_slug(tenant.tenant_id)
        if not rb and str(tenant.tenant_id).isdigit():
            rb = main_db.get_reseller_bot(int(tenant.tenant_id))
        if rb and int(rb["owner_telegram_id"]) == tg_user["id"]:
            supply = main_db.get_reseller_supply(tg_user["id"])
            configured = main_db.get_product(supply["product_id"]) if supply["model"] == "fixed_product" and supply["product_id"] is not None else None
            inventory = main_db.get_reseller_product_inventory(tg_user["id"])
            selected = ([configured] if configured is not None else []) + [
                main_db.get_product(x["product_id"])
                for x in inventory
                if int(x["qty_remaining"] or 0) > 0
            ]
        else:
            selected = []
"""

MINI_OVER_GUARD = f"""        if any({_kind("record")} == "composite" for record in selected):
            raise HTTPException(403, "composite_unsupported")
"""

MINI_OVER_BLOCK = (
    '    if operation == "api_reseller_overview" and tenant.tenant_id:\n'
    + MINI_OVER_SELECT
    + MINI_OVER_GUARD
)


def _build_reference(rap_s: str, db_s: str, hu_s: str, mini_s: str):
    # 1. reseller_auto_provision.py
    rap_ref = rap_s.replace("async def provision_auto_config(", RAP_HELPER + "async def provision_auto_config(", 1)
    rap_ref = edit(rap_ref, "provision_auto_config", "    if not isinstance(quantity, int) or quantity < 1:\n", RAP_AUTO_LOCAL_GUARD + "    if not isinstance(quantity, int) or quantity < 1:\n")
    rap_ref = edit(
        rap_ref,
        "provision_auto_config",
        "        remaining = main_db.get_reseller_product_credit(owner_id, fixed_product_id)\n",
        RAP_AUTO_MAIN_FIXED_GUARD + "        remaining = main_db.get_reseller_product_credit(owner_id, fixed_product_id)\n",
    )
    rap_ref = edit(rap_ref, "provision_test_config", '    volume_gb = plan["volume_mb"] / 1024.0\n', RAP_TEST_GUARD + '    volume_gb = plan["volume_mb"] / 1024.0\n')
    rap_ref = edit(
        rap_ref,
        "provision_reseller_fixed_product",
        '    if not product or not product["is_active"] or not product["is_auto_provision"]:\n',
        RAP_FIXED_GUARD + '    if not product or not product["is_active"] or not product["is_auto_provision"]:\n',
    )

    # 2. database.py
    db_ref = edit(db_s, "get_reseller_product_inventory", DB_INV_OLD, DB_INV_REF)

    # 3. handlers_user.py
    hu_ref = hu_s
    hu_ref = edit(hu_ref, "reseller_panel_open", "        fixed = [dict(x)", HU_PANEL_GUARD + "        fixed = [dict(x)")
    hu_ref = edit(hu_ref, "cb_reseller_fixed_product", "        if not item or", HU_PICK_GUARD + "        if not item or")
    hu_ref = edit(hu_ref, "cb_reseller_fixed_random_username", "        # همان پنلی", HU_FIXED_FULFILL_GUARD + "        # همان پنلی")
    hu_ref = edit(hu_ref, "reseller_fixed_product_username", "        # پنل واقعی", HU_FIXED_FULFILL_GUARD + "        # پنل واقعی")
    hu_ref = edit(hu_ref, "_resreq_after_basics", '        if tier["model"] == "fixed_product" and not', HU_AFTER_BASICS_GUARD + '        if tier["model"] == "fixed_product" and not')
    hu_ref = edit(hu_ref, "_resreq_step_supply_model", "            await state.update_data(resreq_supply_model=options[0])\n", HU_STEP_MODEL_GUARD + "            await state.update_data(resreq_supply_model=options[0])\n")
    hu_ref = edit(hu_ref, "reseller_request_supply_model", "        await state.update_data(resreq_supply_model=supply_model)\n", HU_SUPPLY_CB_GUARD + "        await state.update_data(resreq_supply_model=supply_model)\n")
    hu_ref = edit(hu_ref, "_resreq_ask_supply_product", "        if not products:\n", HU_ASK_GUARD + "        if not products:\n")
    hu_ref = edit(hu_ref, "reseller_request_supply_product", "        if not product:\n", HU_RESREQ_PRODUCT_GUARD + "        if not product:\n")
    hu_ref = edit(hu_ref, "reseller_request_supply_qty", "        tier = await _resreq_tier(state)\n", HU_RESREQ_QTY_GUARD + "        tier = await _resreq_tier(state)\n")
    hu_ref = edit(hu_ref, "_resreq_finalize", "        await state.clear()\n", HU_RESREQ_FINALIZE_GUARD + "        await state.clear()\n")
    hu_ref = edit(hu_ref, "reseller_request_choose_payment", "        allowed =", HU_RESREQ_PAY_GUARD + "        allowed =")
    hu_ref = edit(hu_ref, "reseller_request_payment_phone", "        key =", HU_RESREQ_PAY_GUARD + "        key =")
    hu_ref = edit(
        hu_ref,
        "reseller_request_receipt_catch",
        "            file_id, receipt_type = _receipt_payload(message)",
        "".join("    " + line + "\n" for line in HU_RESREQ_PAY_GUARD.splitlines())
        + "            file_id, receipt_type = _receipt_payload(message)",
    )

    # 4. miniapp/server.py
    sig = "def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):"
    mini_ref = edit(
        mini_s,
        "get_verified_user",
        sig,
        "def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):",
    )
    mini_ref = edit(
        mini_ref,
        "get_verified_user",
        '    tg_user = result["user"]\n',
        '    tg_user = result["user"]\n' + MINI_SELECT + MINI_CAT_BLOCK + MINI_QUOTE_BLOCK + MINI_OVER_BLOCK,
    )
    return rap_ref, db_ref, hu_ref, mini_ref


EXPECT = {
    # --- P3-A: reseller_auto_provision.py (10 mutants) ---
    "rap_omit_main_fixed_check": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[auto_product_id]", "DID NOT RAISE"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[auto_supply_fallback]", "DID NOT RAISE"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[test_supply_fallback_dict]", "DID NOT RAISE"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[test_supply_fallback_row]", "DID NOT RAISE"),
    ],
    "rap_check_supply_id_only": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[auto_product_id]", "DID NOT RAISE"),
    ],
    "rap_check_product_id_only": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[auto_supply_fallback]", "DID NOT RAISE"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[test_supply_fallback_dict]", "DID NOT RAISE"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[test_supply_fallback_row]", "DID NOT RAISE"),
    ],
    "rap_late_after_create_user": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[auto_product_id]", "reached get_provider"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[test_supply_fallback_dict]", "reached get_provider"),
    ],
    "rap_late_after_consume_credit": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[auto_supply_fallback]", "reached get_provider"),
    ],
    "rap_wrong_reason": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[auto_product_id]", "did not match"),
    ],
    "rap_leak_product_name": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_composite_refused[auto_product_id]", "leaked product name"),
    ],
    "rap_overstrict_legacy_fixed": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls[auto_product_id_legacy]", "Composite"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls[auto_supply_fallback_legacy]", "Composite"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls[test_supply_fallback_legacy]", "Composite"),
    ],
    "rap_overstrict_premigration": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls[premigration_auto_fixed]", "Composite"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls[premigration_test_fixed]", "Composite"),
    ],
    "rap_overstrict_unrelated_or_volume": [
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls[auto_product_id_legacy]", "Composite"),
        (f"{SENS}::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls[volume_credit_unrelated_composite]", "Composite"),
    ],
    # --- P3-B: database.py:2882 & handlers_user.py:2302,2326 (10 mutants) ---
    "inv_sql_drop_service_kind": [
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[mixed_fixed_mode]", "exposed real composite"),
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[retained_composite_volume_mode]", "exposed real composite"),
        (f"{SENS}::test_native_inventory_cb_reseller_fixed_product_refuses_real_composite[fixed_product]", "DID NOT RAISE"),
        (f"{SENS}::test_native_inventory_cb_reseller_fixed_product_refuses_real_composite[volume_credit]", "DID NOT RAISE"),
    ],
    "panel_omit_filter": [
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[mixed_fixed_mode]", "exposed real composite"),
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[all_composite_fixed_mode]", "exposed real composite"),
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[retained_composite_volume_mode]", "exposed real composite"),
    ],
    "panel_silent_exclude_no_warning": [
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[mixed_fixed_mode]", "missing explicit sanitized composite warning"),
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[retained_composite_volume_mode]", "missing explicit sanitized composite warning"),
    ],
    "panel_warning_leaks_name": [
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[mixed_fixed_mode]", "leaked composite product name"),
    ],
    "panel_spurious_warning_on_legacy": [
        (f"{SENS}::test_native_inventory_legacy_and_premigration_controls[panel_fixed]", "spurious composite warning"),
        (f"{SENS}::test_native_inventory_legacy_and_premigration_controls[panel_volume]", "spurious composite warning"),
        (f"{SENS}::test_native_inventory_legacy_and_premigration_controls[premigration_panel]", "spurious composite warning"),
    ],
    "panel_overstrict_legacy": [
        (f"{SENS}::test_native_inventory_reseller_panel_open_excludes_real_composite[mixed_fixed_mode]", "hid valid legacy"),
        (f"{SENS}::test_native_inventory_legacy_and_premigration_controls[panel_fixed]", "reseller_fixed:"),
    ],
    "panel_overstrict_premigration": [
        (f"{SENS}::test_native_inventory_legacy_and_premigration_controls[premigration_panel]", "reseller_fixed:"),
    ],
    "pick_omit_guard": [
        (f"{SENS}::test_native_inventory_cb_reseller_fixed_product_refuses_real_composite[fixed_product]", "DID NOT RAISE"),
        (f"{SENS}::test_native_inventory_cb_reseller_fixed_product_refuses_real_composite[volume_credit]", "DID NOT RAISE"),
    ],
    "pick_late_after_state": [
        (f"{SENS}::test_native_inventory_cb_reseller_fixed_product_refuses_real_composite[fixed_product]", "preserved"),
    ],
    "pick_overstrict_legacy_and_premig": [
        (f"{SENS}::test_native_inventory_legacy_and_premigration_controls[pick_legacy]", "composite_unsupported"),
        (f"{SENS}::test_native_inventory_legacy_and_premigration_controls[premigration_pick]", "composite_unsupported"),
    ],
    # --- P3-C: miniapp/server.py:470 api_reseller_overview (8 mutants) ---
    "overview_fixed_model_only": [
        (f"{SENS}::test_native_reseller_overview_retained_composite_inventory_refused[volume_credit_retained_positive_composite]", "executed auth upsert"),
    ],
    "overview_supply_id_only": [
        (f"{SENS}::test_native_reseller_overview_retained_composite_inventory_refused[volume_credit_retained_positive_composite]", "executed auth upsert"),
        (f"{SENS}::test_native_reseller_overview_retained_composite_inventory_refused[fixed_product_native_positive_composite_inventory]", "executed auth upsert"),
    ],
    "overview_post_upsert": [
        (f"{SENS}::test_native_reseller_overview_retained_composite_inventory_refused[volume_credit_retained_positive_composite]", "executed auth upsert"),
        (f"{SENS}::test_native_reseller_overview_retained_composite_inventory_refused[fixed_product_native_positive_composite_inventory]", "executed auth upsert"),
    ],
    "overview_wrong_detail": [
        (f"{SENS}::test_native_reseller_overview_retained_composite_inventory_refused[volume_credit_retained_positive_composite]", "must refuse retained composite"),
    ],
    "overview_overstrict_retained_legacy": [
        (f"{SENS}::test_native_reseller_overview_controls_and_nondisclosure[volume_credit_retained_legacy_inventory]", "permitted volume_credit overview failed"),
        (f"{SENS}::test_native_reseller_overview_controls_and_nondisclosure[premigration_volume_retained_legacy_inventory]", "permitted volume_credit overview failed"),
    ],
    "overview_overstrict_unrelated_foreign": [
        (f"{SENS}::test_native_reseller_overview_controls_and_nondisclosure[volume_credit_unrelated_and_foreign_composite]", "permitted volume_credit overview failed"),
    ],
    "overview_overstrict_premigration": [
        (f"{SENS}::test_native_reseller_overview_controls_and_nondisclosure[premigration_volume_retained_legacy_inventory]", "permitted volume_credit overview failed"),
    ],
    "overview_foreign_owner_leak": [
        (f"{SENS}::test_native_reseller_overview_controls_and_nondisclosure[foreign_owner_volume_retained_composite]", "composite_unsupported"),
    ],
    # --- P3-D: handlers_user.py:4732,4814,4972 fixed-tier/model FSM (12 mutants) ---
    "fsm_after_basics_omit_prewrite": [
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[all_auto_composite-after_basics_tier]", "resreq_bot_choice"),
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[setting_only_composite-after_basics_tier]", "resreq_bot_choice"),
    ],
    "fsm_step_model_omit_prewrite": [
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[all_auto_composite-step_supply_model_single]", "resreq_supply_model"),
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[setting_only_composite-step_supply_model_single]", "resreq_supply_model"),
    ],
    "fsm_supply_cb_omit_prewrite": [
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[all_auto_composite-supply_model_callback]", "resreq_supply_model"),
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[setting_only_composite-supply_model_callback]", "resreq_supply_model"),
    ],
    "fsm_silent_filter_to_empty_fallback": [
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[all_auto_composite-after_basics_tier]", "DID NOT RAISE"),
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[all_auto_composite-step_supply_model_single]", "DID NOT RAISE"),
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[all_auto_composite-supply_model_callback]", "DID NOT RAISE"),
    ],
    "fsm_ignore_setting_allowlist": [
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[setting_only_composite-after_basics_tier]", "resreq_bot_choice"),
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[setting_only_composite-step_supply_model_single]", "resreq_supply_model"),
        (f"{FSM}::test_fixed_tier_or_model_all_composite_refused_before_fsm_transition[setting_only_composite-supply_model_callback]", "resreq_supply_model"),
    ],
    "fsm_mixed_omit_menu_filter": [
        (f"{FSM}::test_fixed_tier_or_model_mixed_menu_filters_composite_and_preserves_legacy[after_basics_tier]", "exposed composite supply button"),
        (f"{FSM}::test_fixed_tier_or_model_mixed_menu_filters_composite_and_preserves_legacy[step_supply_model_single]", "exposed composite supply button"),
        (f"{FSM}::test_fixed_tier_or_model_mixed_menu_filters_composite_and_preserves_legacy[supply_model_callback]", "exposed composite supply button"),
    ],
    "fsm_overstrict_reject_mixed": [
        (f"{FSM}::test_fixed_tier_or_model_mixed_menu_filters_composite_and_preserves_legacy[after_basics_tier]", "composite_unsupported"),
        (f"{FSM}::test_fixed_tier_or_model_mixed_menu_filters_composite_and_preserves_legacy[step_supply_model_single]", "composite_unsupported"),
        (f"{FSM}::test_fixed_tier_or_model_mixed_menu_filters_composite_and_preserves_legacy[supply_model_callback]", "composite_unsupported"),
    ],
    "fsm_overstrict_empty_with_inactive_composite": [
        (f"{FSM}::test_fixed_tier_or_model_genuine_empty_catalog_fallback_preserved[after_basics_tier]", "composite_unsupported"),
        (f"{FSM}::test_fixed_tier_or_model_genuine_empty_catalog_fallback_preserved[step_supply_model_single]", "composite_unsupported"),
        (f"{FSM}::test_fixed_tier_or_model_genuine_empty_catalog_fallback_preserved[supply_model_callback]", "composite_unsupported"),
    ],
    "fsm_overstrict_after_basics_nonfixed": [
        (f"{FSM}::test_nonfixed_and_premigration_resreq_controls[after_basics_vip_volume_with_all_composite_fixed]", "composite_unsupported"),
    ],
    "fsm_overstrict_step_model_nonfixed": [
        (f"{FSM}::test_nonfixed_and_premigration_resreq_controls[step_supply_model_single_volume_with_all_composite_fixed]", "composite_unsupported"),
        (f"{FSM}::test_nonfixed_and_premigration_resreq_controls[step_supply_model_both_options_with_all_composite_fixed]", "composite_unsupported"),
    ],
    "fsm_overstrict_cb_volume": [
        (f"{FSM}::test_nonfixed_and_premigration_resreq_controls[supply_model_callback_volume_with_all_composite_fixed]", "composite_unsupported"),
    ],
    "fsm_overstrict_premigration": [
        (f"{FSM}::test_nonfixed_and_premigration_resreq_controls[premigration_after_basics_fixed]", "composite_unsupported"),
        (f"{FSM}::test_nonfixed_and_premigration_resreq_controls[premigration_step_supply_model_fixed]", "composite_unsupported"),
        (f"{FSM}::test_nonfixed_and_premigration_resreq_controls[premigration_supply_model_callback_fixed]", "composite_unsupported"),
    ],
}


def variants(rap_s: str, db_s: str, hu_s: str, mini_s: str):
    rap_ref, db_ref, hu_ref, mini_ref = _build_reference(rap_s, db_s, hu_s, mini_s)
    yield "reference", rap_ref, db_ref, hu_ref, mini_ref

    # --- P3-A: reseller_auto_provision.py (10 mutants) ---
    yield "rap_omit_main_fixed_check", edit(rap_ref, "provision_auto_config", RAP_AUTO_MAIN_FIXED_GUARD, ""), db_ref, hu_ref, mini_ref
    yield "rap_check_supply_id_only", edit(
        rap_ref, "provision_auto_config",
        "main_fixed_product = main_db.get_product(fixed_product_id)",
        'main_fixed_product = main_db.get_product(supply["product_id"]) if supply["product_id"] else None',
    ), db_ref, hu_ref, mini_ref
    yield "rap_check_product_id_only", edit(
        rap_ref, "provision_auto_config",
        "main_fixed_product = main_db.get_product(fixed_product_id)",
        'main_fixed_product = main_db.get_product(int(product.get("id") or 0)) if int(product.get("id") or 0) else None',
    ), db_ref, hu_ref, mini_ref
    late_create = edit(rap_ref, "provision_auto_config", RAP_AUTO_MAIN_FIXED_GUARD, "")
    late_create = edit(
        late_create,
        "provision_auto_config",
        "    if is_fixed_product:\n        if not main_db.consume_reseller_product_credit",
        "    if is_fixed_product:\n" + RAP_AUTO_MAIN_FIXED_GUARD + "        if not main_db.consume_reseller_product_credit",
    )
    yield "rap_late_after_create_user", late_create, db_ref, hu_ref, mini_ref
    late_consume = edit(rap_ref, "provision_auto_config", RAP_AUTO_MAIN_FIXED_GUARD, "")
    late_consume = edit(
        late_consume,
        "provision_auto_config",
        "    if user_id is not None:\n",
        "    if is_fixed_product and _is_composite_row(main_db.get_product(fixed_product_id)):\n        raise ProvisionError('Composite products are not supported for reseller fixed-product supply.')\n    if user_id is not None:\n",
    )
    yield "rap_late_after_consume_credit", late_consume, db_ref, hu_ref, mini_ref
    yield "rap_wrong_reason", edit(
        rap_ref, "provision_auto_config",
        'raise ProvisionError("Composite products are not supported for reseller fixed-product supply.")',
        'raise ProvisionError("Selected fixed supply product is unavailable.")',
    ), db_ref, hu_ref, mini_ref
    yield "rap_leak_product_name", edit(
        rap_ref, "provision_auto_config",
        'raise ProvisionError("Composite products are not supported for reseller fixed-product supply.")',
        'raise ProvisionError(f"Composite product {main_fixed_product[\'name\']} unsupported.")',
    ), db_ref, hu_ref, mini_ref
    yield "rap_overstrict_legacy_fixed", edit(
        rap_ref, "provision_auto_config",
        "if _is_composite_row(main_fixed_product):",
        'if main_fixed_product is not None and "service_kind" in main_fixed_product.keys() and main_fixed_product["service_kind"] in ("composite", "legacy"):',
    ), db_ref, hu_ref, mini_ref
    yield "rap_overstrict_premigration", edit(
        rap_ref, "provision_auto_config",
        "if _is_composite_row(main_fixed_product):",
        'if main_fixed_product is not None and ("service_kind" not in main_fixed_product.keys() or main_fixed_product["service_kind"] == "composite"):',
    ), db_ref, hu_ref, mini_ref
    yield "rap_overstrict_unrelated_or_volume", edit(
        rap_ref, "provision_auto_config",
        '    supply = main_db.get_reseller_supply(owner_id)\n',
        '    if any(_is_composite_row(main_db.get_product(r["product_id"])) for r in main_db.get_reseller_product_inventory(owner_id)):\n        raise ProvisionError("Composite products are not supported.")\n    supply = main_db.get_reseller_supply(owner_id)\n',
    ), db_ref, hu_ref, mini_ref

    # --- P3-B: database.py:2882 & handlers_user.py:2302,2326 (10 mutants) ---
    yield "inv_sql_drop_service_kind", rap_ref, db_s, hu_ref, mini_ref
    yield "panel_omit_filter", rap_ref, db_ref, edit(hu_ref, "reseller_panel_open", HU_PANEL_GUARD, ""), mini_ref
    yield "panel_silent_exclude_no_warning", rap_ref, db_ref, edit(
        hu_ref, "reseller_panel_open",
        '            logging.getLogger(__name__).warning("Excluded %d composite reseller inventory item(s) from reseller_panel_open.", len(_excluded_composite))\n',
        "            pass\n",
    ), mini_ref
    yield "panel_warning_leaks_name", rap_ref, db_ref, edit(
        hu_ref, "reseller_panel_open",
        '            logging.getLogger(__name__).warning("Excluded %d composite reseller inventory item(s) from reseller_panel_open.", len(_excluded_composite))\n',
        '            logging.getLogger(__name__).warning("Excluded composite item %s", _excluded_composite[0]["name"])\n',
    ), mini_ref
    yield "panel_spurious_warning_on_legacy", rap_ref, db_ref, edit(
        hu_ref, "reseller_panel_open",
        "        if _excluded_composite:\n",
        "        if True:\n",
    ), mini_ref
    yield "panel_overstrict_legacy", rap_ref, db_ref, edit(
        hu_ref, "reseller_panel_open",
        'inventory = [r for r in inventory if not ("service_kind" in r.keys() and r["service_kind"] == "composite")]',
        'inventory = [r for r in inventory if not ("service_kind" in r.keys() and r["service_kind"] in ("composite", "legacy"))]',
    ), mini_ref
    yield "panel_overstrict_premigration", rap_ref, db_ref, edit(
        hu_ref, "reseller_panel_open",
        'inventory = [r for r in inventory if not ("service_kind" in r.keys() and r["service_kind"] == "composite")]',
        'inventory = [r for r in inventory if "service_kind" in r.keys() and r["service_kind"] != "composite"]',
    ), mini_ref
    yield "pick_omit_guard", rap_ref, db_ref, edit(hu_ref, "cb_reseller_fixed_product", HU_PICK_GUARD, ""), mini_ref
    late_pick = edit(hu_ref, "cb_reseller_fixed_product", HU_PICK_GUARD, "")
    late_pick = edit(late_pick, "cb_reseller_fixed_product", "        await call.answer()\n", HU_PICK_GUARD + "        await call.answer()\n")
    yield "pick_late_after_state", rap_ref, db_ref, late_pick, mini_ref
    yield "pick_overstrict_legacy_and_premig", rap_ref, db_ref, edit(
        hu_ref, "cb_reseller_fixed_product",
        'if item is not None and "service_kind" in item.keys() and item["service_kind"] == "composite":',
        'if item is not None and ("service_kind" not in item.keys() or item["service_kind"] in ("composite", "legacy")):',
    ), mini_ref

    # --- P3-C: miniapp/server.py:470 api_reseller_overview (8 mutants) ---
    fixed_only_select = """        rb = main_db.get_reseller_bot_by_slug(tenant.tenant_id)
        if not rb and str(tenant.tenant_id).isdigit():
            rb = main_db.get_reseller_bot(int(tenant.tenant_id))
        if rb and int(rb["owner_telegram_id"]) == tg_user["id"]:
            supply = main_db.get_reseller_supply(tg_user["id"])
            if supply["model"] == "fixed_product":
                configured = main_db.get_product(supply["product_id"]) if supply["product_id"] is not None else None
                inventory = main_db.get_reseller_product_inventory(tg_user["id"])
                selected = ([configured] if configured is not None else []) + [
                    main_db.get_product(x["product_id"])
                    for x in inventory
                    if int(x["qty_remaining"] or 0) > 0
                ]
            else:
                selected = []
        else:
            selected = []
"""
    yield "overview_fixed_model_only", rap_ref, db_ref, hu_ref, edit(mini_ref, "get_verified_user", MINI_OVER_SELECT, fixed_only_select)
    yield "overview_supply_id_only", rap_ref, db_ref, hu_ref, edit(
        mini_ref, "get_verified_user",
        '            selected = ([configured] if configured is not None else []) + [\n'
        '                main_db.get_product(x["product_id"])\n'
        '                for x in inventory\n'
        '                if int(x["qty_remaining"] or 0) > 0\n'
        '            ]\n',
        '            selected = [configured] if configured is not None else []\n',
    )
    post_upsert = edit(mini_ref, "get_verified_user", MINI_OVER_BLOCK, "")
    post_upsert = edit(post_upsert, "get_verified_user", '    return tg_user["id"], tenant.db, tenant\n', MINI_OVER_BLOCK + '    return tg_user["id"], tenant.db, tenant\n')
    yield "overview_post_upsert", rap_ref, db_ref, hu_ref, post_upsert
    yield "overview_wrong_detail", rap_ref, db_ref, hu_ref, edit(
        mini_ref, "get_verified_user",
        MINI_OVER_BLOCK,
        MINI_OVER_BLOCK.replace('"composite_unsupported"', '"unsupported"'),
    )
    yield "overview_overstrict_retained_legacy", rap_ref, db_ref, hu_ref, edit(
        mini_ref, "get_verified_user",
        MINI_OVER_BLOCK,
        MINI_OVER_BLOCK.replace(
            f'if any({_kind("record")} == "composite" for record in selected):',
            f'if any({_kind("record")} == "composite" for record in selected) or (supply["model"] == "volume_credit" and bool(selected)):',
        ),
    )
    yield "overview_overstrict_unrelated_foreign", rap_ref, db_ref, hu_ref, edit(
        mini_ref, "get_verified_user",
        MINI_OVER_BLOCK,
        MINI_OVER_BLOCK.replace(
            f'if any({_kind("record")} == "composite" for record in selected):',
            f'if any({_kind("record")} == "composite" for record in selected) or any({_kind("p")} == "composite" for p in main_db.get_all_products()):',
        ),
    )
    yield "overview_overstrict_premigration", rap_ref, db_ref, hu_ref, edit(
        mini_ref, "get_verified_user",
        MINI_OVER_BLOCK,
        MINI_OVER_BLOCK.replace(
            f'{_kind("record")} == "composite"',
            f'({_kind("record")} == "composite" or (record is not None and "service_kind" not in record.keys()))',
        ),
    )
    yield "overview_foreign_owner_leak", rap_ref, db_ref, hu_ref, edit(
        mini_ref, "get_verified_user",
        MINI_OVER_BLOCK,
        MINI_OVER_BLOCK.replace(
            'if rb and int(rb["owner_telegram_id"]) == tg_user["id"]:',
            "if rb:",
        ).replace('tg_user["id"]', 'int(rb["owner_telegram_id"])'),
    )

    # --- P3-D: handlers_user.py:4732,4814,4972 fixed-tier/model FSM (12 mutants) ---
    yield "fsm_after_basics_omit_prewrite", rap_ref, db_ref, edit(hu_ref, "_resreq_after_basics", HU_AFTER_BASICS_GUARD, ""), mini_ref
    yield "fsm_step_model_omit_prewrite", rap_ref, db_ref, edit(hu_ref, "_resreq_step_supply_model", HU_STEP_MODEL_GUARD, ""), mini_ref
    yield "fsm_supply_cb_omit_prewrite", rap_ref, db_ref, edit(hu_ref, "reseller_request_supply_model", HU_SUPPLY_CB_GUARD, ""), mini_ref
    silent_fsm = edit(hu_ref, "_resreq_after_basics", HU_AFTER_BASICS_GUARD, "")
    silent_fsm = edit(
        silent_fsm, "_resreq_after_basics",
        'if tier["model"] == "fixed_product" and not (await asyncio.to_thread(db.get_reseller_fixed_products)):',
        'if tier["model"] == "fixed_product" and not [p for p in (await asyncio.to_thread(db.get_reseller_fixed_products)) if not ("service_kind" in p.keys() and p["service_kind"] == "composite")]:',
    )
    silent_fsm = edit(silent_fsm, "_resreq_step_supply_model", HU_STEP_MODEL_GUARD, "")
    silent_fsm = edit(silent_fsm, "reseller_request_supply_model", HU_SUPPLY_CB_GUARD, "")
    silent_fsm = edit(
        silent_fsm, "_resreq_ask_supply_product",
        HU_ASK_GUARD,
        '        products = [p for p in products if not ("service_kind" in p.keys() and p["service_kind"] == "composite")]\n',
    )
    yield "fsm_silent_filter_to_empty_fallback", rap_ref, db_ref, silent_fsm, mini_ref
    ignore_allow = hu_ref
    for fn_name in ("_resreq_after_basics", "_resreq_step_supply_model", "reseller_request_supply_model"):
        ignore_allow = edit(
            ignore_allow,
            fn_name,
            "_fixed_raw = await asyncio.to_thread(db.get_reseller_fixed_products)",
            '_fixed_raw = [p for p in (await asyncio.to_thread(db.get_all_products)) if p["is_active"] and p["is_auto_provision"]]',
        )
    yield "fsm_ignore_setting_allowlist", rap_ref, db_ref, ignore_allow, mini_ref
    yield "fsm_mixed_omit_menu_filter", rap_ref, db_ref, edit(hu_ref, "_resreq_ask_supply_product", HU_ASK_GUARD, ""), mini_ref
    reject_mixed = hu_ref
    for fn_name in ("_resreq_after_basics", "_resreq_step_supply_model", "reseller_request_supply_model"):
        reject_mixed = edit(
            reject_mixed,
            fn_name,
            "if _fixed_raw and not _fixed_legacy:",
            "if len(_fixed_legacy) < len(_fixed_raw):",
        )
    yield "fsm_overstrict_reject_mixed", rap_ref, db_ref, reject_mixed, mini_ref
    empty_inactive = hu_ref
    for fn_name in ("_resreq_after_basics", "_resreq_step_supply_model", "reseller_request_supply_model"):
        empty_inactive = edit(
            empty_inactive,
            fn_name,
            "if _fixed_raw and not _fixed_legacy:",
            'if (_fixed_raw and not _fixed_legacy) or any("service_kind" in p.keys() and p["service_kind"] == "composite" for p in (await asyncio.to_thread(db.get_all_products))):',
        )
    yield "fsm_overstrict_empty_with_inactive_composite", rap_ref, db_ref, empty_inactive, mini_ref
    yield "fsm_overstrict_after_basics_nonfixed", rap_ref, db_ref, edit(
        hu_ref, "_resreq_after_basics",
        HU_AFTER_BASICS_GUARD,
        HU_AFTER_BASICS_GUARD.replace('if tier["model"] == "fixed_product":', "if True:"),
    ), mini_ref
    yield "fsm_overstrict_step_model_nonfixed", rap_ref, db_ref, edit(
        hu_ref, "_resreq_step_supply_model",
        "        axes = await _resreq_axes(state)\n",
        "        axes = await _resreq_axes(state)\n"
        "        _fixed_raw = await asyncio.to_thread(db.get_reseller_fixed_products)\n"
        '        if _fixed_raw and not [p for p in _fixed_raw if not ("service_kind" in p.keys() and p["service_kind"] == "composite")]:\n'
        '            raise ValueError("composite_unsupported")\n',
    ), mini_ref
    yield "fsm_overstrict_cb_volume", rap_ref, db_ref, edit(
        hu_ref, "reseller_request_supply_model",
        HU_SUPPLY_CB_GUARD,
        HU_SUPPLY_CB_GUARD.replace('if supply_model == "fixed_product":', "if True:"),
    ), mini_ref
    premig_fsm = hu_ref
    for fn_name in ("_resreq_after_basics", "_resreq_step_supply_model", "reseller_request_supply_model"):
        premig_fsm = edit(
            premig_fsm,
            fn_name,
            '_fixed_legacy = [p for p in _fixed_raw if not ("service_kind" in p.keys() and p["service_kind"] == "composite")]',
            '_fixed_legacy = [p for p in _fixed_raw if "service_kind" in p.keys() and p["service_kind"] != "composite"]',
        )
    yield "fsm_overstrict_premigration", rap_ref, db_ref, premig_fsm, mini_ref
