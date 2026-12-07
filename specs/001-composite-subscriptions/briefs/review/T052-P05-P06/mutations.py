"""Real-code production mutations for T052 Batch 3 (P05 + P06)."""

SOURCES = (
    "extra_gateway_payment.py",
    "extra_gateway_user.py",
    "extra_gateway_admin.py",
)

P05_NEW = "tests/integration/test_composite_t052_p05_extra_gateway_payment.py"
P06_NEW = "tests/integration/test_composite_t052_p06_extra_gateway_adapters.py"
DIRECT_PAYABLE = "tests/integration/test_composite_extra_direct_payable_guards.py"
SEL_PAYABLE = "tests/integration/test_composite_selected_extra_payable.py"
SEL_SETTLE = "tests/integration/test_composite_selected_extra_settlement.py"
SEL_POLL = "tests/integration/test_composite_selected_extra_poll.py"
SEL_ENTRIES = "tests/integration/test_composite_selected_extra_entries.py"
SEL_ADMIN = "tests/integration/test_composite_selected_extra_admin.py"
ADMIN_LIST = "tests/integration/test_composite_extra_admin_list_guards.py::test_list_composite_admission"
P11_PREMIG = "tests/integration/test_composite_extra_gateway_premigration_and_multiitem.py"
RESELLER_LATER_EXTRA = "tests/integration/test_composite_reseller_settlement_later.py::test_settlement_later[later-extra]"
RESELLER_LATER_DELIVER = "tests/integration/test_composite_reseller_settlement_later.py::test_settlement_later[later-deliver]"


def replace_once(source: str, old: str, new: str) -> str:
    count = source.count(old)
    assert count == 1, f"expected 1 match, got {count} for snippet:\n{old}"
    return source.replace(old, new, 1)


def variants(baseline: dict[str, str]):
    egp = baseline["extra_gateway_payment.py"]
    usr = baseline["extra_gateway_user.py"]
    adm = baseline["extra_gateway_admin.py"]

    # =========================================================================
    # T052-P05: extra_gateway_payment.py (26 mutants)
    # =========================================================================

    # 1-3: create_invoice_for
    yield (
        "egp_create_missing_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(payment_ref_is_composite, db, kind, ref_id):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice creation")\n'
            '        raise ExtraGatewayError("composite_unsupported")',
            '    if False and await asyncio.to_thread(payment_ref_is_composite, db, kind, ref_id):\n'
            '        raise ExtraGatewayError("composite_unsupported")',
        ),
        [P05_NEW, SEL_PAYABLE],
    )
    yield (
        "egp_create_late_after_pending_lookup",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(payment_ref_is_composite, db, kind, ref_id):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice creation")\n'
            '        raise ExtraGatewayError("composite_unsupported")\n'
            '    spec(gateway)\n'
            '    if not is_available(db, gateway):\n'
            '        raise ExtraGatewayError("این درگاه در حال حاضر فعال یا کامل تنظیم نشده است.")\n\n'
            '    existing = await asyncio.to_thread(db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id)',
            '    spec(gateway)\n'
            '    if not is_available(db, gateway):\n'
            '        raise ExtraGatewayError("این درگاه در حال حاضر فعال یا کامل تنظیم نشده است.")\n\n'
            '    existing = await asyncio.to_thread(db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id)\n'
            '    if await asyncio.to_thread(payment_ref_is_composite, db, kind, ref_id):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice creation")\n'
            '        raise ExtraGatewayError("composite_unsupported")',
        ),
        [P05_NEW, SEL_PAYABLE],
    )
    yield (
        "egp_create_overstrict_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(payment_ref_is_composite, db, kind, ref_id):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice creation")\n'
            '        raise ExtraGatewayError("composite_unsupported")',
            '    if True:\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice creation")\n'
            '        raise ExtraGatewayError("composite_unsupported")',
        ),
        [P05_NEW, SEL_PAYABLE],
    )

    # 4-6: check_invoice
    yield (
        "egp_check_missing_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice check")\n'
            '        return "error:composite_unsupported"',
            '    if False and await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        return "error:composite_unsupported"',
        ),
        [P05_NEW, SEL_SETTLE],
    )
    yield (
        "egp_check_late_after_completed",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice check")\n'
            '        return "error:composite_unsupported"\n'
            '    if invoice["status"] == "completed":\n'
            '        return "already_delivered"',
            '    if invoice["status"] == "completed":\n'
            '        return "already_delivered"\n'
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice check")\n'
            '        return "error:composite_unsupported"',
        ),
        [P05_NEW, SEL_SETTLE],
    )
    yield (
        "egp_check_overstrict_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice check")\n'
            '        return "error:composite_unsupported"',
            '    if True:\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice check")\n'
            '        return "error:composite_unsupported"',
        ),
        [P05_NEW, SEL_SETTLE],
    )

    # 7-8: _finalize_reseller
    yield (
        "egp_reseller_missing_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if row_is_composite(invoice) or await asyncio.to_thread(\n'
            '        payment_ref_is_composite, db, "reseller_request", request_id\n'
            '    ):\n'
            '        logger.warning("Refusing composite_unsupported reseller_request in extra_gateway _finalize_reseller")\n'
            '        return "composite_unsupported"',
            '    if False:\n'
            '        return "composite_unsupported"',
        ),
        [P05_NEW, RESELLER_LATER_EXTRA],
    )
    yield (
        "egp_reseller_overstrict_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if row_is_composite(invoice) or await asyncio.to_thread(\n'
            '        payment_ref_is_composite, db, "reseller_request", request_id\n'
            '    ):\n'
            '        logger.warning("Refusing composite_unsupported reseller_request in extra_gateway _finalize_reseller")\n'
            '        return "composite_unsupported"',
            '    if True:\n'
            '        logger.warning("Refusing composite_unsupported reseller_request in extra_gateway _finalize_reseller")\n'
            '        return "composite_unsupported"',
        ),
        [P05_NEW],
    )

    # 9-11: deliver
    yield (
        "egp_deliver_missing_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway delivery")\n'
            '        return "composite_unsupported"',
            '    if False and await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        return "composite_unsupported"',
        ),
        [P05_NEW, RESELLER_LATER_DELIVER],
    )
    yield (
        "egp_deliver_late_after_order_status_alert",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway delivery")\n'
            '        return "composite_unsupported"\n'
            '    if kind == "wallet_topup":\n'
            '        return await abangateway_payment.finalize_paid_topup(db, ref_id)\n'
            '    if kind == "reseller_request":\n'
            '        return await _finalize_reseller(db, bot, invoice)\n'
            '    order = await asyncio.to_thread(db.get_order, ref_id)\n'
            '    if not order:\n'
            '        await _notify_admins(db, bot, f"⚠️ پرداخت {title} برای سفارش #{ref_id} دریافت شد ولی سفارش پیدا نشد.")\n'
            '        return "⚠️ پرداخت شما دریافت شد ولی سفارش یافت نشد. با پشتیبانی تماس بگیرید."\n'
            '    if order["status"] not in ("pending", "approved"):\n'
            '        await _notify_admins(\n'
            '            db, bot,\n'
            '            f"⚠️ پرداخت {title} برای سفارش #{ref_id} (کاربر {invoice[\'user_id\']}) دریافت شد "\n'
            '            f"ولی وضعیت سفارش «{order[\'status\']}» است. لطفاً دستی رسیدگی کنید.",\n'
            '        )\n'
            '        return "⚠️ پرداخت شما دریافت شد ولی این سفارش دیگر فعال نیست. با پشتیبانی تماس بگیرید."',
            '    if kind == "wallet_topup":\n'
            '        return await abangateway_payment.finalize_paid_topup(db, ref_id)\n'
            '    if kind == "reseller_request":\n'
            '        return await _finalize_reseller(db, bot, invoice)\n'
            '    order = await asyncio.to_thread(db.get_order, ref_id)\n'
            '    if not order:\n'
            '        await _notify_admins(db, bot, f"⚠️ پرداخت {title} برای سفارش #{ref_id} دریافت شد ولی سفارش پیدا نشد.")\n'
            '        return "⚠️ پرداخت شما دریافت شد ولی سفارش یافت نشد. با پشتیبانی تماس بگیرید."\n'
            '    if order["status"] not in ("pending", "approved"):\n'
            '        await _notify_admins(\n'
            '            db, bot,\n'
            '            f"⚠️ پرداخت {title} برای سفارش #{ref_id} (کاربر {invoice[\'user_id\']}) دریافت شد "\n'
            '            f"ولی وضعیت سفارش «{order[\'status\']}» است. لطفاً دستی رسیدگی کنید.",\n'
            '        )\n'
            '        return "⚠️ پرداخت شما دریافت شد ولی این سفارش دیگر فعال نیست. با پشتیبانی تماس بگیرید."\n'
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway delivery")\n'
            '        return "composite_unsupported"',
        ),
        [P05_NEW, RESELLER_LATER_DELIVER],
    )
    yield (
        "egp_deliver_overstrict_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway delivery")\n'
            '        return "composite_unsupported"',
            '    if True:\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway delivery")\n'
            '        return "composite_unsupported"',
        ),
        [P05_NEW],
    )

    # 12-13: process_invoice
    yield (
        "egp_process_missing_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice processing")\n'
            '        return "error:composite_unsupported", ""',
            '    if False and await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        return "error:composite_unsupported", ""',
        ),
        [P05_NEW, SEL_SETTLE],
    )
    yield (
        "egp_process_overstrict_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice processing")\n'
            '        return "error:composite_unsupported", ""',
            '    if True:\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway invoice processing")\n'
            '        return "error:composite_unsupported", ""',
        ),
        [P05_NEW, SEL_SETTLE],
    )

    # 14-17: ref_still_payable
    yield (
        "egp_payable_missing_order_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway order in ref_still_payable")\n'
            '            return False',
            '        if False:\n'
            '            return False',
        ),
        [P05_NEW],
    )
    yield (
        "egp_payable_missing_reseller_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '        if await asyncio.to_thread(_reseller_invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway reseller_request in ref_still_payable")\n'
            '            return False',
            '        if False:\n'
            '            return False',
        ),
        [P05_NEW, SEL_PAYABLE],
    )
    yield (
        "egp_payable_reseller_calls_db_getter",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            'def _reseller_invoice_is_composite(db, invoice) -> bool:\n'
            '    if row_is_composite(invoice):\n'
            '        return True\n'
            '    get_conn = getattr(db, "_get_conn", None)\n'
            '    if callable(get_conn):\n'
            '        with get_conn() as conn:\n'
            '            return invoice_is_composite(db, invoice, conn=conn)\n'
            '    return invoice_is_composite(db, invoice)',
            'def _reseller_invoice_is_composite(db, invoice) -> bool:\n'
            '    return invoice_is_composite(db, invoice)',
        ),
        [DIRECT_PAYABLE],
    )
    yield (
        "egp_payable_overstrict_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if row_is_composite(invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway ref_still_payable")\n'
            '        return False',
            '    if True:\n'
            '        return False',
        ),
        [P05_NEW, SEL_PAYABLE],
    )

    # 18-21: process_stars_payment
    yield (
        "egp_stars_missing_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway Stars payment")\n'
            '        return "composite_unsupported"',
            '    if False and await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        return "composite_unsupported"',
        ),
        [P05_NEW, SEL_SETTLE],
    )
    yield (
        "egp_stars_before_foreign_check",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if not invoice or invoice["gateway"] != "tgstars" or int(invoice["user_id"]) != int(user_id):\n'
            '        await _notify_admins(db, bot, f"⚠️ پرداخت استارز با payload نامعتبر از کاربر {user_id} (شارژ {charge_id}). دستی بررسی کن.")\n'
            '        return "⚠️ پرداخت دریافت شد ولی فاکتور یافت نشد. با پشتیبانی تماس بگیرید."\n'
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway Stars payment")\n'
            '        return "composite_unsupported"',
            '    if invoice and await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway Stars payment")\n'
            '        return "composite_unsupported"\n'
            '    if not invoice or invoice["gateway"] != "tgstars" or int(invoice["user_id"]) != int(user_id):\n'
            '        await _notify_admins(db, bot, f"⚠️ پرداخت استارز با payload نامعتبر از کاربر {user_id} (شارژ {charge_id}). دستی بررسی کن.")\n'
            '        return "⚠️ پرداخت دریافت شد ولی فاکتور یافت نشد. با پشتیبانی تماس بگیرید."',
        ),
        [P05_NEW],
    )
    yield (
        "egp_stars_late_after_meta_merge",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway Stars payment")\n'
            '        return "composite_unsupported"\n'
            '    if currency != "XTR" or int(total_amount) != int(invoice["payable_amount"] or 0):\n'
            '        await _notify_admins(db, bot, f"⚠️ مبلغ استارز فاکتور #{invoice_id} با مقدار پرداخت‌شده نمی‌خواند (شارژ {charge_id}).")\n'
            '        return "⚠️ مبلغ پرداخت‌شده با فاکتور نمی‌خواند. با پشتیبانی تماس بگیرید."\n'
            '    await asyncio.to_thread(db.merge_extra_invoice_meta, invoice_id, {"charge_id": charge_id})',
            '    if currency != "XTR" or int(total_amount) != int(invoice["payable_amount"] or 0):\n'
            '        await _notify_admins(db, bot, f"⚠️ مبلغ استارز فاکتور #{invoice_id} با مقدار پرداخت‌شده نمی‌خواند (شارژ {charge_id}).")\n'
            '        return "⚠️ مبلغ پرداخت‌شده با فاکتور نمی‌خواند. با پشتیبانی تماس بگیرید."\n'
            '    await asyncio.to_thread(db.merge_extra_invoice_meta, invoice_id, {"charge_id": charge_id})\n'
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway Stars payment")\n'
            '        return "composite_unsupported"',
        ),
        [P05_NEW, SEL_SETTLE],
    )
    yield (
        "egp_stars_overstrict_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '    if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway Stars payment")\n'
            '        return "composite_unsupported"',
            '    if True:\n'
            '        logger.warning("Refusing composite_unsupported extra_gateway Stars payment")\n'
            '        return "composite_unsupported"',
        ),
        [P05_NEW, SEL_SETTLE],
    )

    # 22-26: poll_loop
    yield (
        "egp_poll_missing_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '                if await asyncio.to_thread(invoice_is_composite, db, invoice):\n',
            '                if False and await asyncio.to_thread(invoice_is_composite, db, invoice):\n',
        ),
        [P05_NEW, SEL_POLL],
    )
    yield (
        "egp_poll_pollutes_last_checked",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '                    last_refused[invoice["id"]] = now\n',
            '                    last_checked[invoice["id"]] = now\n                    last_refused[invoice["id"]] = now\n',
        ),
        [P05_NEW, SEL_POLL],
    )
    yield (
        "egp_poll_missing_12s_throttle",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '                    if refused_at is not None and now - refused_at < 12:\n'
            '                        continue',
            '                    if False and refused_at is not None and now - refused_at < 12:\n'
            '                        continue',
        ),
        [P05_NEW],
    )
    yield (
        "egp_poll_uncaught_send_error",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '                    try:\n'
            '                        await bot.send_message(invoice["user_id"], "composite_unsupported")\n'
            '                    except Exception:\n'
            '                        pass',
            '                    await bot.send_message(invoice["user_id"], "composite_unsupported")',
        ),
        [P05_NEW],
    )
    yield (
        "egp_poll_overstrict_guard",
        "extra_gateway_payment.py",
        replace_once(
            egp,
            '                if await asyncio.to_thread(invoice_is_composite, db, invoice):\n',
            '                if True:\n',
        ),
        [P05_NEW, SEL_POLL],
    )

    # =========================================================================
    # T052-P06: extra_gateway_user.py (12 mutants)
    # =========================================================================

    # 27-29: stars_pre_checkout
    yield (
        "user_pre_missing_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '            and await asyncio.to_thread(invoice_is_composite, db, invoice)\n'
            '        ):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway Stars pre-checkout")',
            '            and False\n'
            '        ):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway Stars pre-checkout")',
        ),
        [P06_NEW, SEL_ENTRIES],
    )
    yield (
        "user_pre_discloses_to_foreign",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '            and invoice["gateway"] == "tgstars"\n'
            '            and int(invoice["user_id"]) == query.from_user.id\n'
            '            and await asyncio.to_thread(invoice_is_composite, db, invoice)',
            '            and invoice["gateway"] == "tgstars"\n'
            '            and await asyncio.to_thread(invoice_is_composite, db, invoice)',
        ),
        [P06_NEW],
    )
    yield (
        "user_pre_overstrict_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '            and await asyncio.to_thread(invoice_is_composite, db, invoice)\n'
            '        ):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway Stars pre-checkout")',
            '            and True\n'
            '        ):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway Stars pre-checkout")',
        ),
        [P06_NEW, SEL_ENTRIES],
    )

    # 30-32: stars_successful_payment
    yield (
        "user_success_missing_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '            and await asyncio.to_thread(invoice_is_composite, db, invoice)\n'
            '        ):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway Stars successful payment")',
            '            and False\n'
            '        ):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway Stars successful payment")',
        ),
        [P06_NEW, SEL_ENTRIES],
    )
    yield (
        "user_success_discloses_to_foreign",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '            and invoice["gateway"] == "tgstars"\n'
            '            and int(invoice["user_id"]) == int(message.from_user.id)\n'
            '            and await asyncio.to_thread(invoice_is_composite, db, invoice)',
            '            and invoice["gateway"] == "tgstars"\n'
            '            and await asyncio.to_thread(invoice_is_composite, db, invoice)',
        ),
        [P06_NEW],
    )
    yield (
        "user_success_overstrict_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '            and await asyncio.to_thread(invoice_is_composite, db, invoice)\n'
            '        ):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway Stars successful payment")',
            '            and True\n'
            '        ):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway Stars successful payment")',
        ),
        [P06_NEW, SEL_ENTRIES],
    )

    # 33-35: cb_check_extra_gateway
    yield (
        "user_check_missing_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway user status check")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return',
            '        if False:\n'
            '            return',
        ),
        [P06_NEW, SEL_ENTRIES],
    )
    yield (
        "user_check_late_after_progress",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway user status check")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return\n'
            '        await call.answer("در حال بررسی وضعیت پرداخت...")',
            '        await call.answer("در حال بررسی وضعیت پرداخت...")\n'
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway user status check")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return',
        ),
        [P06_NEW, SEL_ENTRIES],
    )
    yield (
        "user_check_overstrict_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway user status check")',
            '        if True:\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway user status check")',
        ),
        [P06_NEW, SEL_ENTRIES],
    )

    # 36-38: _order_label & make_order_handler
    yield (
        "user_label_missing_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '        if await asyncio.to_thread(order_is_composite, db, order):\n'
            '            logger.warning("Refusing composite_unsupported order in extra_gateway _order_label")\n'
            '            raise egp.ExtraGatewayError("composite_unsupported")',
            '        if False:\n'
            '            raise egp.ExtraGatewayError("composite_unsupported")',
        ),
        [P06_NEW],
    )
    yield (
        "user_entry_missing_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '            if await asyncio.to_thread(order_is_composite, db, order):\n'
            '                logger.warning("Refusing composite_unsupported order in extra_gateway user entry")\n'
            '                await call.answer("composite_unsupported", show_alert=True)\n'
            '                return',
            '            if False:\n'
            '                return',
        ),
        [P06_NEW],
    )
    yield (
        "user_entry_overstrict_guard",
        "extra_gateway_user.py",
        replace_once(
            usr,
            '            if await asyncio.to_thread(order_is_composite, db, order):\n'
            '                logger.warning("Refusing composite_unsupported order in extra_gateway user entry")',
            '            if True:\n'
            '                logger.warning("Refusing composite_unsupported order in extra_gateway user entry")',
        ),
        [P06_NEW],
    )

    # =========================================================================
    # T052-P06: extra_gateway_admin.py (13 mutants)
    # =========================================================================

    # 39-42: _has_any_composite_extra_invoice & _show_invoices
    yield (
        "admin_list_missing_full_scan",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '    return any(invoice_is_composite(db, row) for row in rows)',
            '    return False',
        ),
        [P06_NEW, SEL_ADMIN],
    )
    yield (
        "admin_list_passes_conn_skipping_dict_getters",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '    with get_conn() as conn:\n'
            '        rows = conn.execute("SELECT * FROM extra_gateway_invoices").fetchall()\n'
            '    return any(invoice_is_composite(db, row) for row in rows)',
            '    with get_conn() as conn:\n'
            '        rows = conn.execute("SELECT * FROM extra_gateway_invoices").fetchall()\n'
            '        return any(invoice_is_composite(db, row, conn=conn) for row in rows)',
        ),
        [ADMIN_LIST],
    )
    yield (
        "admin_list_limits_scan_to_page50",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        rows = conn.execute("SELECT * FROM extra_gateway_invoices").fetchall()',
            '        rows = conn.execute("SELECT * FROM extra_gateway_invoices ORDER BY id DESC LIMIT 50").fetchall()',
        ),
        [P06_NEW, SEL_ADMIN],
    )
    yield (
        "admin_list_overstrict_guard",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '    return any(invoice_is_composite(db, row) for row in rows)',
            '    return True',
        ),
        [P06_NEW, SEL_ADMIN],
    )

    # 43-45: cb_view_xgw_invoice
    yield (
        "admin_view_missing_guard",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin view")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return',
            '        if False:\n'
            '            return',
        ),
        [P06_NEW, SEL_ADMIN],
    )
    yield (
        "admin_view_before_admin_only",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '    async def cb_view_xgw_invoice(call: CallbackQuery):\n'
            '        if not admin_only(call.from_user.id):\n'
            '            return await call.answer()\n'
            '        invoice_id = callback_id(call.data, "view_xgw_invoice")\n'
            '        invoice = await asyncio.to_thread(db.get_extra_invoice, invoice_id) if invoice_id else None\n'
            '        if not invoice:\n'
            '            await call.answer("فاکتور یافت نشد.", show_alert=True)\n'
            '            return\n'
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin view")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return',
            '    async def cb_view_xgw_invoice(call: CallbackQuery):\n'
            '        invoice_id = callback_id(call.data, "view_xgw_invoice")\n'
            '        invoice = await asyncio.to_thread(db.get_extra_invoice, invoice_id) if invoice_id else None\n'
            '        if invoice and await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin view")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return\n'
            '        if not admin_only(call.from_user.id):\n'
            '            return await call.answer()\n'
            '        if not invoice:\n'
            '            await call.answer("فاکتور یافت نشد.", show_alert=True)\n'
            '            return',
        ),
        [P06_NEW],
    )
    yield (
        "admin_view_overstrict_guard",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin view")',
            '        if True:\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin view")',
        ),
        [P06_NEW, SEL_ADMIN],
    )

    # 46-48: cb_check_xgw_invoice
    yield (
        "admin_check_missing_guard",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin check")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return',
            '        if False:\n'
            '            return',
        ),
        [P06_NEW, SEL_ADMIN],
    )
    yield (
        "admin_check_late_after_progress",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin check")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return\n'
            '        await call.answer("در حال بررسی...")',
            '        await call.answer("در حال بررسی...")\n'
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin check")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return',
        ),
        [P06_NEW, SEL_ADMIN],
    )
    yield (
        "admin_check_overstrict_guard",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin check")',
            '        if True:\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin check")',
        ),
        [P06_NEW, SEL_ADMIN],
    )

    # 49-51: cb_cancel_xgw_invoice
    yield (
        "admin_cancel_missing_guard",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin cancel")\n'
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            '            return',
            '        if False:\n'
            '            return',
        ),
        [P06_NEW, SEL_ADMIN],
    )
    yield (
        "admin_cancel_double_alert_on_mixed_refresh",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        await _show_invoices(call, invoice["gateway"], emit_alert=False)',
            '        await _show_invoices(call, invoice["gateway"])',
        ),
        [P06_NEW],
    )
    yield (
        "admin_cancel_overstrict_guard",
        "extra_gateway_admin.py",
        replace_once(
            adm,
            '        if await asyncio.to_thread(invoice_is_composite, db, invoice):\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin cancel")',
            '        if True:\n'
            '            logger.warning("Refusing composite_unsupported extra_gateway admin cancel")',
        ),
        [P06_NEW, SEL_ADMIN],
    )
