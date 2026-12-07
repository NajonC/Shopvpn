"""Real-code production mutation definitions for T052-P01 and T052-P02.

Covers missing guards, late guards, TOCTOU write-boundary regressions, foreign-target opacity,
secondary multi-item parsing, and over-strict variants rejecting valid legacy rows across all five
modified production modules.
"""

SOURCES = [
    "composite/identification.py",
    "config_delivery.py",
    "direct_panel_provision.py",
    "reseller_auto_provision.py",
    "database.py",
]


def once(source: str, target: str, replacement: str) -> str:
    assert source.count(target) == 1, f"expected 1 match, got {source.count(target)}: {target!r}"
    return source.replace(target, replacement, 1)


def variants(baseline: dict[str, str]):
    ident = baseline["composite/identification.py"]
    delivery = baseline["config_delivery.py"]
    direct = baseline["direct_panel_provision.py"]
    reseller = baseline["reseller_auto_provision.py"]
    db = baseline["database.py"]

    t_p01_ident = ["tests/integration/test_composite_t052_identification_and_delivery_origin.py"]
    t_t051_ident = [
        "tests/integration/test_composite_identification.py",
        "tests/integration/test_composite_direct_renewal_identification.py",
    ]
    t_delivery = [
        "tests/integration/test_composite_delivery_guards.py",
        "tests/integration/test_composite_typed_order_receipt_delivery.py::test_deliver_config_to_user_typed_associations_composite_refused",
        "tests/integration/test_composite_typed_order_receipt_delivery.py::test_deliver_config_to_user_typed_collision_missing_and_premigration_controls",
        "tests/integration/test_composite_t052_identification_and_delivery_origin.py",
    ]
    t_direct = [
        "tests/integration/test_composite_direct_guards.py",
        "tests/characterization/test_direct_provision.py",
    ]
    t_reseller = [
        "tests/integration/test_composite_reseller_provision_guards.py",
        "tests/integration/test_composite_reseller_supply_native_guards.py::test_reseller_auto_provision_fixed_main_db_composite_refused",
        "tests/integration/test_composite_reseller_supply_native_guards.py::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls",
        "tests/characterization/test_unsupported_surfaces.py::test_auto_config_fixed_product_supply_crashes_on_a_store_product_row",
    ]
    t_f3 = [
        "tests/integration/test_composite_card_expiry_finding3.py",
        "tests/integration/test_composite_card_expiry_sql_guards.py",
    ]
    t_maint = [
        "tests/integration/test_composite_card_expiry_finding3.py",
        "tests/integration/test_composite_crypto_maintenance.py",
        "tests/integration/test_composite_abangateway_maintenance.py",
        "tests/integration/test_composite_blupal_maintenance.py",
        "tests/integration/test_composite_noapay_maintenance.py",
    ]
    t_toctou = [
        "tests/integration/test_composite_card_expiry_finding3.py",
        "tests/integration/test_composite_hardening_toctou_diagnostics_referral.py::test_p14_provider_bulk_toctou",
    ]

    # --- 1. composite/identification.py (11 mutations) ---
    yield (
        "ident_skip_renewal_branch",
        "composite/identification.py",
        once(ident, '    if _row_get(order, "is_renewal"):', '    if False and _row_get(order, "is_renewal"):'),
        t_p01_ident,
    )
    yield (
        "ident_drop_stock_alias",
        "composite/identification.py",
        once(ident, '        if target_kind in {"config", "stock"}:', '        if target_kind == "config":'),
        t_p01_ident,
    )
    yield (
        "ident_foreign_custom_leak",
        "composite/identification.py",
        once(
            ident,
            "            if order_user_id is not None and cc_user_id is not None and cc_user_id != order_user_id:\n                return False",
            "            if False:\n                return False",
        ),
        [*t_t051_ident, *t_delivery],
    )
    yield (
        "ident_foreign_config_leak",
        "composite/identification.py",
        once(
            ident,
            "            if order_user_id is not None and cfg_user_id is not None and cfg_user_id != order_user_id:\n                return False",
            "            if False:\n                return False",
        ),
        [*t_p01_ident, *t_t051_ident],
    )
    yield (
        "ident_drop_reverse_bank_lookup",
        "composite/identification.py",
        once(
            ident,
            "    reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)",
            "    reverse_orders = []",
        ),
        t_p01_ident,
    )
    yield (
        "ident_overstrict_transfer_owner",
        "composite/identification.py",
        once(
            ident,
            '    if _row_get(order, "user_id") != expected_owner_id:\n        return False',
            "    if False:\n        return False",
        ),
        t_p01_ident,
    )
    yield (
        "ident_drop_multiitem_marker",
        "composite/identification.py",
        once(
            ident,
            "    if not isinstance(text, str) or _RESELLER_SUPPLY_MARKER not in text:\n        return product_ids",
            "    if True:\n        return product_ids",
        ),
        [*t_p01_ident, *t_f3],
    )
    yield (
        "ident_overstrict_nonfixed_model",
        "composite/identification.py",
        once(
            ident,
            '    if request is None or _row_get(request, "supply_model") != "fixed_product":',
            "    if request is None:",
        ),
        [*t_p01_ident, *t_f3],
    )
    yield (
        "ident_drop_request_row_marker",
        "composite/identification.py",
        once(
            ident,
            "def reseller_request_is_composite(db: Any, request: Any, *, conn: Any = None) -> bool:\n"
            '    """Classify a reseller supply request via explicit marker or fixed-product catalog links."""\n'
            "    if row_is_composite(request):\n        return True",
            "def reseller_request_is_composite(db: Any, request: Any, *, conn: Any = None) -> bool:\n"
            '    """Classify a reseller supply request via explicit marker or fixed-product catalog links."""\n'
            "    if False:\n        return True",
        ),
        t_p01_ident,
    )
    yield (
        "ident_overstrict_wallet_topup_collision",
        "composite/identification.py",
        once(ident, '    if kind == "order":', '    if kind in {"order", "wallet_topup"}:'),
        [*t_p01_ident, *t_f3],
    )
    yield (
        "ident_overstrict_order_always_true",
        "composite/identification.py",
        once(
            ident,
            "def order_is_composite(db: Any, order: Any, *, conn: Any = None) -> bool:\n"
            '    """Classify an order via its explicit marker, product namespace, or owned renewal target."""\n'
            "    return _order_is_composite(db, order, conn=conn)",
            "def order_is_composite(db: Any, order: Any, *, conn: Any = None) -> bool:\n"
            '    """Classify an order via its explicit marker, product namespace, or owned renewal target."""\n'
            "    return True",
        ),
        t_p01_ident,
    )

    # --- 2. config_delivery.py (3 mutations) ---
    yield (
        "delivery_missing_guard",
        "config_delivery.py",
        once(delivery, "        if order is not None and order_is_composite(db, order):", "        if False:"),
        t_delivery,
    )
    yield (
        "delivery_late_guard_after_send",
        "config_delivery.py",
        once(
            once(
                delivery,
                '    if db is not None and order_id is not None:\n'
                '        order = db.get_order(order_id)\n'
                '        if order is not None and order_is_composite(db, order):\n'
                '            logger.warning("Refusing legacy config delivery for composite_unsupported order")\n'
                '            raise ValueError(\n'
                '                "composite_unsupported: legacy config delivery cannot deliver composite orders"\n'
                '            )\n\n',
                "",
            ),
            "    if final_price is not None:",
            '    if db is not None and order_id is not None:\n'
            '        order = db.get_order(order_id)\n'
            '        if order is not None and order_is_composite(db, order):\n'
            '            logger.warning("Refusing legacy config delivery for composite_unsupported order")\n'
            '            raise ValueError(\n'
            '                "composite_unsupported: legacy config delivery cannot deliver composite orders"\n'
            '            )\n'
            "    if final_price is not None:",
        ),
        t_delivery,
    )
    yield (
        "delivery_overstrict_guard",
        "config_delivery.py",
        once(delivery, "        if order is not None and order_is_composite(db, order):", "        if order is not None:"),
        t_delivery,
    )

    # --- 3. direct_panel_provision.py (4 mutations) ---
    yield (
        "direct_missing_product_guard",
        "direct_panel_provision.py",
        once(direct, "        row_is_composite(product)", "        False"),
        t_direct,
    )
    yield (
        "direct_missing_order_guard",
        "direct_panel_provision.py",
        once(direct, "        or (order is not None and order_is_composite(db, order))", "        or False"),
        t_direct,
    )
    yield (
        "direct_late_guard_after_provider",
        "direct_panel_provision.py",
        once(
            once(
                direct,
                '    order = db.get_order(order_id) if (db is not None and order_id is not None) else None\n'
                '    product_id = _row_get(product, "id")\n'
                '    if (\n'
                '        row_is_composite(product)\n'
                '        or (db is not None and product_id and row_is_composite(db.get_product(product_id)))\n'
                '        or (order is not None and order_is_composite(db, order))\n'
                '    ):\n'
                '        logger.warning("Refusing legacy direct provisioning for composite_unsupported target")\n'
                '        raise ProvisionError(\n'
                '            "composite_unsupported: legacy direct provisioning cannot provision composite products or orders"\n'
                '        )\n\n',
                "",
            ),
            "    provider = get_provider(server)\n",
            "    provider = get_provider(server)\n"
            '    order = db.get_order(order_id) if (db is not None and order_id is not None) else None\n'
            '    product_id = _row_get(product, "id")\n'
            '    if (\n'
            '        row_is_composite(product)\n'
            '        or (db is not None and product_id and row_is_composite(db.get_product(product_id)))\n'
            '        or (order is not None and order_is_composite(db, order))\n'
            '    ):\n'
            '        logger.warning("Refusing legacy direct provisioning for composite_unsupported target")\n'
            '        raise ProvisionError(\n'
            '            "composite_unsupported: legacy direct provisioning cannot provision composite products or orders"\n'
            '        )\n',
        ),
        t_direct,
    )
    yield (
        "direct_overstrict_guard",
        "direct_panel_provision.py",
        once(direct, "        row_is_composite(product)", "        True"),
        t_direct,
    )

    # --- 4. reseller_auto_provision.py (8 mutations) ---
    yield (
        "reseller_auto_missing_local_product_guard",
        "reseller_auto_provision.py",
        once(reseller, "    if row_is_composite(product):\n        _refuse_composite()\n    if local_db is not None:", "    if False:\n        _refuse_composite()\n    if local_db is not None:"),
        t_reseller,
    )
    yield (
        "reseller_auto_missing_order_guard",
        "reseller_auto_provision.py",
        once(reseller, "            if order is not None and order_is_composite(local_db, order):", "            if False:"),
        t_reseller,
    )
    yield (
        "reseller_auto_missing_main_fixed_guard",
        "reseller_auto_provision.py",
        once(reseller, "        if candidate_fixed_id and row_is_composite(main_db.get_product(candidate_fixed_id)):", "        if False:"),
        t_reseller,
    )
    yield (
        "reseller_auto_overstrict_sqlite_row_fix",
        "reseller_auto_provision.py",
        once(reseller, '        fixed_product_id = int(product.get("id") or 0)', '        fixed_product_id = int(_row_get(product, "id") or 0)'),
        t_reseller,
    )
    yield (
        "reseller_auto_overstrict_all_refused",
        "reseller_auto_provision.py",
        once(reseller, "    if row_is_composite(product):\n        _refuse_composite()\n    if local_db is not None:", "    if True:\n        _refuse_composite()\n    if local_db is not None:"),
        t_reseller,
    )
    yield (
        "reseller_test_missing_plan_guard",
        "reseller_auto_provision.py",
        once(reseller, "    if row_is_composite(plan):\n        _refuse_composite()", "    if False:\n        _refuse_composite()"),
        t_reseller,
    )
    yield (
        "reseller_fixed_missing_product_guard",
        "reseller_auto_provision.py",
        once(reseller, "    product = main_db.get_product(product_id)\n    if row_is_composite(product):", "    product = main_db.get_product(product_id)\n    if False:"),
        t_reseller,
    )
    yield (
        "reseller_fixed_overstrict_guard",
        "reseller_auto_provision.py",
        once(reseller, "    product = main_db.get_product(product_id)\n    if row_is_composite(product):", "    product = main_db.get_product(product_id)\n    if True:"),
        t_reseller,
    )

    # --- 5. database.py (10 mutations) ---
    yield (
        "db_bulk_missing_composite_check",
        "database.py",
        once(db, "                if invoice_is_composite(None, row, conn=conn):", "                if False:"),
        t_maint,
    )
    yield (
        "db_bulk_overstrict_reject_all",
        "database.py",
        once(db, "                if invoice_is_composite(None, row, conn=conn):", "                if True:"),
        t_maint,
    )
    yield (
        "db_bulk_toctou_blanket_update",
        "database.py",
        once(
            db,
            '                    conn.execute(\n'
            '                        f"UPDATE {table} SET status=?, updated_at=? "\n'
            '                        f"WHERE {where_sql} AND id IN ({placeholders})",\n'
            '                        (new_status, now, *where_params, *chunk),\n'
            '                    )',
            '                    conn.execute(\n'
            '                        f"UPDATE {table} SET status=?, updated_at=? WHERE {where_sql}",\n'
            '                        (new_status, now, *where_params),\n'
            '                    )',
        ),
        t_toctou,
    )
    yield (
        "db_bulk_toctou_not_in_protected",
        "database.py",
        once(
            db,
            '            allowed_ids = []\n'
            '            protected_count = 0\n'
            '            for row in rows:\n'
            '                if invoice_is_composite(None, row, conn=conn):\n'
            '                    protected_count += 1\n'
            '                else:\n'
            '                    allowed_ids.append(row["id"])\n'
            '            if protected_count > 0:\n'
            '                logger.warning(\n'
            '                    "Skipping %d composite_unsupported %s invoice(s) during %s",\n'
            '                    protected_count,\n'
            '                    provider_label,\n'
            '                    op_label,\n'
            '                )\n'
            '            if not allowed_ids:\n'
            '                return\n'
            '            for start in range(0, len(allowed_ids), _INVOICE_MAINTENANCE_CHUNK_SIZE):\n'
            '                chunk = allowed_ids[start:start + _INVOICE_MAINTENANCE_CHUNK_SIZE]\n'
            '                placeholders = ",".join("?" for _ in chunk)\n'
            '                if new_status is not None:\n'
            '                    conn.execute(\n'
            '                        f"UPDATE {table} SET status=?, updated_at=? "\n'
            '                        f"WHERE {where_sql} AND id IN ({placeholders})",\n'
            '                        (new_status, now, *where_params, *chunk),\n'
            '                    )\n'
            '                else:\n'
            '                    conn.execute(\n'
            '                        f"DELETE FROM {table} WHERE {where_sql} AND id IN ({placeholders})",\n'
            '                        (*where_params, *chunk),\n'
            '                    )',
            '            protected_ids = []\n'
            '            allowed_ids = []\n'
            '            for row in rows:\n'
            '                if invoice_is_composite(None, row, conn=conn):\n'
            '                    protected_ids.append(row["id"])\n'
            '                else:\n'
            '                    allowed_ids.append(row["id"])\n'
            '            if protected_ids:\n'
            '                logger.warning(\n'
            '                    "Skipping %d composite_unsupported %s invoice(s) during %s",\n'
            '                    len(protected_ids),\n'
            '                    provider_label,\n'
            '                    op_label,\n'
            '                )\n'
            '            if not allowed_ids:\n'
            '                return\n'
            '            excl = f" AND id NOT IN ({\',\'.join(\'?\' for _ in protected_ids)})" if protected_ids else ""\n'
            '            if new_status is not None:\n'
            '                conn.execute(\n'
            '                    f"UPDATE {table} SET status=?, updated_at=? WHERE {where_sql}{excl}",\n'
            '                    (new_status, now, *where_params, *protected_ids),\n'
            '                )\n'
            '            else:\n'
            '                conn.execute(\n'
            '                    f"DELETE FROM {table} WHERE {where_sql}{excl}",\n'
            '                    (*where_params, *protected_ids),\n'
            '                )',
        ),
        t_toctou,
    )
    yield (
        "db_bulk_missing_warning",
        "database.py",
        once(db, "            if protected_count > 0:", "            if False:"),
        t_maint,
    )
    yield (
        "db_bulk_spurious_warning",
        "database.py",
        once(db, "            if protected_count > 0:", "            if True:"),
        t_f3,
    )
    yield (
        "db_cancel_missing_guard",
        "database.py",
        once(db, "            if row is not None and invoice_is_composite(None, row, conn=conn):", "            if False:"),
        t_maint,
    )
    yield (
        "db_cancel_overstrict_guard",
        "database.py",
        once(db, "            if row is not None and invoice_is_composite(None, row, conn=conn):", "            if row is not None:"),
        t_maint,
    )
    yield (
        "db_c2c_wrong_status",
        "database.py",
        once(
            db,
            '        self._guarded_bulk_invoice_update(\n'
            '            "card_to_card_invoices",\n'
            '            "status=\'pending\' AND expires_at < ?",\n'
            '            (now,),\n'
            '            new_status="manual_review",\n'
            '            now=now,\n'
            '        )',
            '        self._guarded_bulk_invoice_update(\n'
            '            "card_to_card_invoices",\n'
            '            "status=\'pending\' AND expires_at < ?",\n'
            '            (now,),\n'
            '            new_status="expired",\n'
            '            now=now,\n'
            '        )',
        ),
        t_f3,
    )
    yield (
        "db_c2c_wrong_boundary_lte",
        "database.py",
        once(db, '''            "status='pending' AND expires_at < ?",''', '''            "status='pending' AND expires_at <= ?",'''),
        t_f3,
    )
