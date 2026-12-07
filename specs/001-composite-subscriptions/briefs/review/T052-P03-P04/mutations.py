"""Real-code production mutations for T052 Batch 2 (P03 + P04)."""

SOURCES = (
    "database.py",
    "composite/identification.py",
    "abangateway_payment.py",
    "blupal_payment.py",
    "noapay_payment.py",
    "crypto_payment.py",
    "card_to_card_payment.py",
)

P03_NEW = "tests/integration/test_composite_t052_p03_database_boundaries.py"
P04_NEW = "tests/integration/test_composite_t052_p04_payment_engines.py"
STOCK_DB = "tests/integration/test_composite_direct_stock_database.py"
PENDING_DB = "tests/integration/test_composite_pending_order_receipt.py"
RESELLER_SQL = "tests/integration/test_composite_selected_request_sql.py"
EXTRA_OPEN = "tests/integration/test_composite_extra_open_admission.py::test_open_composite_admission"
EXTRA_HK_ALIAS = "tests/integration/test_composite_extra_housekeeping_alias_poll_failure_guards.py::test_housekeeping_composite_alias"
EXTRA_CANCEL_DIRECT = "tests/integration/test_composite_extra_cancel_alias_guards.py::test_direct_cancel_stock"
EXTRA_P14_DIAG = "tests/integration/test_composite_hardening_toctou_diagnostics_referral.py::test_p14_extra_gateway_sql_diagnostics"
GW_RENEWAL = "tests/integration/test_composite_gateway_renewal_guards.py::test_composite_renewal_refused_before_claim"
EXTRA_CUSTOM_FF = "tests/integration/test_composite_extra_custom_fulfillment_guards.py::test_composite_custom_refused_before_effects"
IDENT_ORIGIN = "tests/integration/test_composite_t052_identification_and_delivery_origin.py"
RESELLER_NONFIXED = "tests/integration/test_composite_reseller_settlement_later.py::test_settlement_later[nonfixed-extra]"
RESELLER_DIRECT_GW = "tests/integration/test_composite_reseller_direct_gateway.py"


def replace_once(source: str, old: str, new: str) -> str:
    count = source.count(old)
    assert count == 1, f"expected 1 match, got {count} for snippet:\n{old}"
    return source.replace(old, new, 1)


def variants(baseline: dict[str, str]):
    db = baseline["database.py"]
    ident = baseline["composite/identification.py"]
    aban = baseline["abangateway_payment.py"]
    blu = baseline["blupal_payment.py"]
    noa = baseline["noapay_payment.py"]
    cry = baseline["crypto_payment.py"]
    c2c = baseline["card_to_card_payment.py"]

    # --- T052-P03: database.py (22 mutants) ---
    yield (
        "db_count_missing_guard",
        "database.py",
        replace_once(
            db,
            '            if row_is_composite(prod):\n                raise ValueError("composite_unsupported")',
            "            if False and row_is_composite(prod):\n                raise ValueError(\"composite_unsupported\")",
        ),
        [P03_NEW, STOCK_DB],
    )
    yield (
        "db_count_overstrict_guard",
        "database.py",
        replace_once(
            db,
            '            if row_is_composite(prod):\n                raise ValueError("composite_unsupported")',
            '            if prod is not None:\n                raise ValueError("composite_unsupported")',
        ),
        [STOCK_DB],
    )
    yield (
        "db_count_setting_before_guard",
        "database.py",
        replace_once(
            db,
            '    def count_available_configs(self, product_id: int) -> int:\n        with self._get_conn() as conn:',
            '    def count_available_configs(self, product_id: int) -> int:\n        _early = self.get_auto_provision_max_qty()\n        with self._get_conn() as conn:',
        ),
        [P03_NEW],
    )
    yield (
        "db_latch_missing_guard",
        "database.py",
        replace_once(
            db,
            '            if row_is_composite(row):\n                raise ValueError("composite_unsupported")',
            '            if False and row_is_composite(row):\n                raise ValueError("composite_unsupported")',
        ),
        [P03_NEW, STOCK_DB],
    )
    yield (
        "db_latch_overstrict_guard",
        "database.py",
        replace_once(
            db,
            '            if row_is_composite(row):\n                raise ValueError("composite_unsupported")',
            '            if row is not None:\n                raise ValueError("composite_unsupported")',
        ),
        [STOCK_DB],
    )
    yield (
        "db_pending_receipt_missing_all_guards",
        "database.py",
        replace_once(
            db,
            '        if row_is_composite(row):\n            raise ValueError("composite_unsupported")\n        with self._get_conn() as conn:\n            if order_is_composite(None, row, conn=conn):\n                raise ValueError("composite_unsupported")',
            "        pass",
        ),
        [P03_NEW, PENDING_DB],
    )
    yield (
        "db_pending_receipt_missing_origin_check",
        "database.py",
        replace_once(
            db,
            '        with self._get_conn() as conn:\n            if order_is_composite(None, row, conn=conn):\n                raise ValueError("composite_unsupported")',
            "        pass",
        ),
        [P03_NEW],
    )
    yield (
        "db_pending_receipt_overstrict",
        "database.py",
        replace_once(
            db,
            '        if row_is_composite(row):\n            raise ValueError("composite_unsupported")',
            '        if row is not None:\n            raise ValueError("composite_unsupported")',
        ),
        [P03_NEW, PENDING_DB],
    )
    yield (
        "db_reseller_approve_missing_guard",
        "database.py",
        replace_once(
            db,
            '            if reseller_request_is_composite(None, req, conn=conn):\n'
            '                logger.warning("Refusing composite_unsupported reseller request payment transition")\n'
            '                raise ValueError("composite_unsupported")\n'
            '            if req["status"] != "awaiting_payment_review":',
            '            if False and reseller_request_is_composite(None, req, conn=conn):\n'
            '                raise ValueError("composite_unsupported")\n'
            '            if req["status"] != "awaiting_payment_review":',
        ),
        [P03_NEW, RESELLER_SQL],
    )
    yield (
        "db_reseller_approve_late_after_status",
        "database.py",
        replace_once(
            db,
            '            if reseller_request_is_composite(None, req, conn=conn):\n'
            '                logger.warning("Refusing composite_unsupported reseller request payment transition")\n'
            '                raise ValueError("composite_unsupported")\n'
            '            if req["status"] != "awaiting_payment_review":\n'
            '                return False',
            '            if req["status"] != "awaiting_payment_review":\n'
            '                return False\n'
            '            if reseller_request_is_composite(None, req, conn=conn):\n'
            '                logger.warning("Refusing composite_unsupported reseller request payment transition")\n'
            '                raise ValueError("composite_unsupported")',
        ),
        [P03_NEW],
    )
    yield (
        "db_reseller_gateway_missing_guard",
        "database.py",
        replace_once(
            db,
            '            if reseller_request_is_composite(None, req, conn=conn):\n'
            '                logger.warning("Refusing composite_unsupported reseller request payment transition")\n'
            '                raise ValueError("composite_unsupported")\n'
            '            if req["status"] != "awaiting_payment":',
            '            if False and reseller_request_is_composite(None, req, conn=conn):\n'
            '                raise ValueError("composite_unsupported")\n'
            '            if req["status"] != "awaiting_payment":',
        ),
        [P03_NEW, RESELLER_SQL],
    )
    yield (
        "db_reseller_gateway_overstrict",
        "database.py",
        replace_once(
            db,
            '            if reseller_request_is_composite(None, req, conn=conn):\n'
            '                logger.warning("Refusing composite_unsupported reseller request payment transition")\n'
            '                raise ValueError("composite_unsupported")\n'
            '            if req["status"] != "awaiting_payment":',
            '            if req is not None:\n'
            '                raise ValueError("composite_unsupported")\n'
            '            if req["status"] != "awaiting_payment":',
        ),
        [P03_NEW, RESELLER_SQL],
    )
    yield (
        "db_extra_list_missing_guard",
        "database.py",
        replace_once(
            db,
            "                if is_composite(row):\n                    protected_count += 1",
            "                if False and is_composite(row):\n                    protected_count += 1",
        ),
        [EXTRA_P14_DIAG],
    )
    yield (
        "db_extra_list_overstrict_guard",
        "database.py",
        replace_once(
            db,
            "                if is_composite(row):\n                    protected_count += 1",
            "                if True:\n                    protected_count += 1",
        ),
        [EXTRA_P14_DIAG],
    )
    yield (
        "db_extra_list_early_break_hides_warning",
        "database.py",
        replace_once(
            db,
            "                elif bound < 0 or len(allowed) < bound:\n                    allowed.append(row)",
            "                elif bound < 0 or len(allowed) < bound:\n                    allowed.append(row)\n                    if bound >= 0 and len(allowed) >= bound:\n                        break",
        ),
        [EXTRA_OPEN],
    )
    yield (
        "db_extra_list_wrong_negative_limit",
        "database.py",
        replace_once(
            db,
            "                elif bound < 0 or len(allowed) < bound:",
            "                elif len(allowed) < bound:",
        ),
        [EXTRA_OPEN],
    )
    yield (
        "db_extra_list_skip_getter_override",
        "database.py",
        replace_once(
            db,
            "        if not self._has_overridden_classification_getters():\n            with self._get_conn() as conn:\n                rows = conn.execute(sql, params).fetchall()",
            "        if True:\n            with self._get_conn() as conn:\n                rows = conn.execute(sql, params).fetchall()",
        ),
        [EXTRA_OPEN],
    )
    yield (
        "db_extra_expire_toctou_not_in_protected",
        "database.py",
        replace_once(
            db,
            '                    allowed_ids = []\n'
            '                    for row in rows:\n'
            '                        if invoice_is_composite(None, row, conn=conn):\n'
            '                            protected_count += 1\n'
            '                        else:\n'
            '                            allowed_ids.append(row["id"])\n'
            '                    if allowed_ids:\n'
            '                        allowed_by_key.append((key, cutoff, allowed_ids))\n'
            '                if protected_count > 0:\n'
            '                    logger.warning(\n'
            '                        "Skipping %d composite_unsupported extra_gateway invoice(s) during expire",\n'
            '                        protected_count,\n'
            '                    )\n'
            '                for key, cutoff, allowed_ids in allowed_by_key:\n'
            '                    for start in range(0, len(allowed_ids), _INVOICE_MAINTENANCE_CHUNK_SIZE):\n'
            '                        chunk = allowed_ids[start:start + _INVOICE_MAINTENANCE_CHUNK_SIZE]\n'
            '                        placeholders = ",".join("?" for _ in chunk)\n'
            '                        conn.execute(\n'
            '                            f"UPDATE extra_gateway_invoices SET status=\'expired\', updated_at=? "\n'
            '                            f"WHERE {where_sql} AND id IN ({placeholders})",\n'
            '                            (now_iso, key, cutoff, *chunk),\n'
            '                        )',
            '                    protected_ids_k = []\n'
            '                    has_allowed = False\n'
            '                    for row in rows:\n'
            '                        if invoice_is_composite(None, row, conn=conn):\n'
            '                            protected_count += 1\n'
            '                            protected_ids_k.append(row["id"])\n'
            '                        else:\n'
            '                            has_allowed = True\n'
            '                    if has_allowed:\n'
            '                        allowed_by_key.append((key, cutoff, protected_ids_k))\n'
            '                if protected_count > 0:\n'
            '                    logger.warning(\n'
            '                        "Skipping %d composite_unsupported extra_gateway invoice(s) during expire",\n'
            '                        protected_count,\n'
            '                    )\n'
            '                for key, cutoff, prot_ids_k in allowed_by_key:\n'
            '                    if prot_ids_k:\n'
            '                        placeholders = ",".join("?" for _ in prot_ids_k)\n'
            '                        conn.execute(\n'
            '                            f"UPDATE extra_gateway_invoices SET status=\'expired\', updated_at=? "\n'
            '                            f"WHERE {where_sql} AND id NOT IN ({placeholders})",\n'
            '                            (now_iso, key, cutoff, *prot_ids_k),\n'
            '                        )\n'
            '                    else:\n'
            '                        conn.execute(\n'
            '                            f"UPDATE extra_gateway_invoices SET status=\'expired\', updated_at=? "\n'
            '                            f"WHERE {where_sql}",\n'
            '                            (now_iso, key, cutoff),\n'
            '                        )',
        ),
        [P03_NEW],
    )
    yield (
        "db_extra_expire_missing_warning",
        "database.py",
        replace_once(
            db,
            '                if protected_count > 0:\n                    logger.warning(\n                        "Skipping %d composite_unsupported extra_gateway invoice(s) during expire",\n                        protected_count,\n                    )',
            "                if False:\n                    pass",
        ),
        [P03_NEW, EXTRA_P14_DIAG],
    )
    yield (
        "db_extra_expire_spurious_warning",
        "database.py",
        replace_once(
            db,
            '                if protected_count > 0:\n                    logger.warning(\n                        "Skipping %d composite_unsupported extra_gateway invoice(s) during expire",\n                        protected_count,\n                    )',
            '                logger.warning(\n                    "Skipping %d composite_unsupported extra_gateway invoice(s) during expire",\n                    protected_count,\n                )',
        ),
        [EXTRA_P14_DIAG],
    )
    yield (
        "db_extra_cancel_skip_override",
        "database.py",
        replace_once(
            db,
            '    def cancel_and_delete_extra_invoice(self, id_: int):\n        if self._has_overridden_classification_getters():',
            '    def cancel_and_delete_extra_invoice(self, id_: int):\n        if False and self._has_overridden_classification_getters():',
        ),
        [EXTRA_CANCEL_DIRECT],
    )
    yield (
        "db_extra_purge_skip_override",
        "database.py",
        replace_once(
            db,
            '        if not self._has_overridden_classification_getters():\n            self._guarded_bulk_invoice_delete("extra_gateway_invoices", where_sql, (cutoff,))',
            '        if True:\n            self._guarded_bulk_invoice_delete("extra_gateway_invoices", where_sql, (cutoff,))',
        ),
        [EXTRA_HK_ALIAS],
    )

    # --- T052-P04: composite/identification.py + 5 legacy payment modules (22 mutants) ---
    yield (
        "ident_missing_get_custom_config_owned",
        "composite/identification.py",
        replace_once(
            ident,
            "            if conn is None and db is not None and order_user_id is not None:",
            "            if False and conn is None and db is not None and order_user_id is not None:",
        ),
        [GW_RENEWAL],
    )
    yield (
        "ident_reseller_request_overstrict_nonfixed",
        "composite/identification.py",
        replace_once(
            ident,
            '    if request is None or _row_get(request, "supply_model") != "fixed_product":\n        return False\n    if row_is_composite(request):\n        return True',
            '    if row_is_composite(request):\n        return True\n    if request is None:\n        return False',
        ),
        [IDENT_ORIGIN, RESELLER_NONFIXED],
    )
    yield (
        "ident_reseller_request_missing_row_marker_on_fixed",
        "composite/identification.py",
        replace_once(
            ident,
            '    if request is None or _row_get(request, "supply_model") != "fixed_product":\n        return False\n    if row_is_composite(request):\n        return True',
            '    if request is None or _row_get(request, "supply_model") != "fixed_product":\n        return False\n    if False and row_is_composite(request):\n        return True',
        ),
        [IDENT_ORIGIN, RESELLER_DIRECT_GW],
    )
    yield (
        "aban_create_missing_guard",
        "abangateway_payment.py",
        replace_once(
            aban,
            '    if payment_ref_is_composite(db, kind, ref_id):\n        logger.warning("Refusing composite_unsupported abangateway invoice creation")\n        raise AbanGatewayPaymentError("composite_unsupported")',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "aban_create_overstrict_guard",
        "abangateway_payment.py",
        replace_once(
            aban,
            "    if payment_ref_is_composite(db, kind, ref_id):",
            "    if True:",
        ),
        [P04_NEW],
    )
    yield (
        "aban_verify_missing_guard",
        "abangateway_payment.py",
        replace_once(
            aban,
            '    if invoice_is_composite(db, invoice_row):\n        logger.warning("Refusing composite_unsupported abangateway invoice verification")\n        return "error:composite_unsupported"',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "aban_verify_late_after_completed",
        "abangateway_payment.py",
        replace_once(
            aban,
            '    if invoice_is_composite(db, invoice_row):\n'
            '        logger.warning("Refusing composite_unsupported abangateway invoice verification")\n'
            '        return "error:composite_unsupported"\n\n'
            '    invoice_id = invoice_row["invoice_id"]\n'
            '    if invoice_row["status"] == "completed":\n'
            '        return "already_delivered"',
            '    invoice_id = invoice_row["invoice_id"]\n'
            '    if invoice_row["status"] == "completed":\n'
            '        return "already_delivered"\n'
            '    if invoice_is_composite(db, invoice_row):\n'
            '        logger.warning("Refusing composite_unsupported abangateway invoice verification")\n'
            '        return "error:composite_unsupported"',
        ),
        [P04_NEW],
    )
    yield (
        "aban_finalize_missing_guard",
        "abangateway_payment.py",
        replace_once(
            aban,
            '    if order_is_composite(db, order):\n        logger.warning("Refusing composite_unsupported order in abangateway finalize_paid_order")\n        return "composite_unsupported"',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "aban_finalize_late_after_status",
        "abangateway_payment.py",
        replace_once(
            aban,
            '    if order_is_composite(db, order):\n'
            '        logger.warning("Refusing composite_unsupported order in abangateway finalize_paid_order")\n'
            '        return "composite_unsupported"\n'
            '    if order["status"] != "pending":\n'
            '        return "✅ این سفارش قبلاً بررسی و تحویل داده شده است."',
            '    if order["status"] != "pending":\n'
            '        return "✅ این سفارش قبلاً بررسی و تحویل داده شده است."\n'
            '    if order_is_composite(db, order):\n'
            '        logger.warning("Refusing composite_unsupported order in abangateway finalize_paid_order")\n'
            '        return "composite_unsupported"',
        ),
        [P04_NEW],
    )
    yield (
        "aban_finalize_warning_prefix_triggers_admin_alert",
        "abangateway_payment.py",
        replace_once(
            aban,
            '        return "composite_unsupported"',
            '        return "⚠️ composite_unsupported"',
        ),
        [EXTRA_CUSTOM_FF],
    )
    yield (
        "aban_finalize_overstrict_guard",
        "abangateway_payment.py",
        replace_once(
            aban,
            "    if order_is_composite(db, order):",
            "    if True:",
        ),
        [P04_NEW],
    )
    yield (
        "blupal_create_missing_guard",
        "blupal_payment.py",
        replace_once(
            blu,
            '    if payment_ref_is_composite(db, kind, ref_id):\n        logger.warning("Refusing composite_unsupported blupal invoice creation")\n        raise BluPalPaymentError("composite_unsupported")',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "blupal_verify_missing_guard",
        "blupal_payment.py",
        replace_once(
            blu,
            '    if invoice_is_composite(db, invoice_row):\n        logger.warning("Refusing composite_unsupported blupal invoice verification")\n        return "error:composite_unsupported"',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "blupal_finalize_missing_guard",
        "blupal_payment.py",
        replace_once(
            blu,
            '    if order_is_composite(db, order):\n        logger.warning("Refusing composite_unsupported order in blupal finalize_paid_order")\n        return "composite_unsupported"',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "noapay_create_missing_guard",
        "noapay_payment.py",
        replace_once(
            noa,
            '    if payment_ref_is_composite(db, kind, ref_id):\n        logger.warning("Refusing composite_unsupported noapay invoice creation")\n        raise NoapayPaymentError("composite_unsupported")',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "noapay_verify_missing_guard",
        "noapay_payment.py",
        replace_once(
            noa,
            '    if invoice_is_composite(db, invoice_row):\n        logger.warning("Refusing composite_unsupported noapay invoice verification")\n        return "error:composite_unsupported"',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "noapay_finalize_missing_guard",
        "noapay_payment.py",
        replace_once(
            noa,
            '    if order_is_composite(db, order):\n        logger.warning("Refusing composite_unsupported order in noapay finalize_paid_order")\n        return "composite_unsupported"',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "crypto_create_missing_guard",
        "crypto_payment.py",
        replace_once(
            cry,
            '    if payment_ref_is_composite(db, kind, ref_id):\n        logger.warning("Refusing composite_unsupported crypto invoice creation")\n        raise CryptoPaymentError("composite_unsupported")',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "crypto_create_overstrict_guard",
        "crypto_payment.py",
        replace_once(
            cry,
            "    if payment_ref_is_composite(db, kind, ref_id):",
            "    if True:",
        ),
        [P04_NEW],
    )
    yield (
        "c2c_create_missing_guard",
        "card_to_card_payment.py",
        replace_once(
            c2c,
            '    if payment_ref_is_composite(db, kind, ref_id):\n        logger.warning("Refusing composite_unsupported card_to_card invoice creation")\n        raise CardToCardError("composite_unsupported")',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "c2c_match_missing_guard",
        "card_to_card_payment.py",
        replace_once(
            c2c,
            '    if invoice_is_composite(db, invoice):\n        logger.warning("Refusing composite_unsupported card_to_card SMS match completion")\n        raise CardToCardError("composite_unsupported")',
            "    pass",
        ),
        [P04_NEW],
    )
    yield (
        "c2c_match_overstrict_guard",
        "card_to_card_payment.py",
        replace_once(
            c2c,
            "    if invoice_is_composite(db, invoice):",
            "    if True:",
        ),
        [P04_NEW],
    )
