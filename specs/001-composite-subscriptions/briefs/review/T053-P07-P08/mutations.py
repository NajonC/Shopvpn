"""Independent deterministic mutations of the real callback guards and dependencies."""
import ast
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVER = "miniapp/server.py"
IDENT = "composite/identification.py"
SOURCES = [SERVER, IDENT]


def function(source, name, old, new, count=1):
    node = next(n for n in ast.parse(source).body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    lines = source.splitlines(True)
    part = "".join(lines[node.lineno - 1:node.end_lineno])
    assert part.count(old) == count, (name, old, part.count(old), count)
    return "".join(lines[:node.lineno - 1]) + part.replace(old, new) + "".join(lines[node.end_lineno:])


def select(file, name, *contains):
    ids = json.loads((HERE / "review-test-nodeids.json").read_text())
    rows = [n for n in ids if n.startswith("tests/integration/" + file + ".py::" + name)
            and all(c in n for c in contains)]
    assert rows, (file, name, contains)
    return rows


def p07(target="bank_reverse", mode="origin_order", initial="new", incoming="completed"):
    return select("test_composite_t053_p07_plisio_origins", "test_plisio_origin_before_payment_and_claim",
                  f"[{target}-{mode}-dict-{initial}-{incoming}]")


def p08(target="bank_reverse", mode="origin_order", initial="pending"):
    return select("test_composite_t053_p08_aban_origins", "test_aban_origin_before_verification_and_claim",
                  f"[{target}-{mode}-dict-{initial}]")


def variants(baseline):
    server, ident = baseline[SERVER], baseline[IDENT]
    pls, aban, helper = "api_plisio_webhook", "api_abangateway_webhook", "_reject_composite_callback_invoice"
    early = '    admission_invoice = _get_callback_invoice_for_admission(db, "plisio", txn_id)\n    _reject_composite_callback_invoice(db, admission_invoice)\n'
    post = '    current_invoice = _get_callback_invoice_for_admission(db, "abangateway", invoice_id)\n    _reject_composite_callback_invoice(db, current_invoice or invoice)\n'
    pre = "    _reject_composite_callback_invoice(db, invoice)\n"

    def one(name, path, source, tests, rule):
        return name, {path: source}, tests, rule

    yield one("plisio-missing-admission", SERVER, function(server, pls, early, ""), p07(), "FR005 before all effects")
    logging = '    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,\n                          raw_body=json.dumps(body, ensure_ascii=False))\n'
    source = function(server, pls, early, "")
    yield one("plisio-late-after-log", SERVER, function(source, pls, logging, logging + early), p07(), "FR005 before first webhook write")
    paid = '    db.update_crypto_invoice_status(txn_id, "completed", currency=currency)\n'
    yield one("plisio-late-after-payment", SERVER, function(source, pls, paid, paid + early), p07(), "FR005 before invoice completion")
    completed = '    if invoice["status"] == "completed":\n        return {"status": "already_completed"}\n'
    yield one("plisio-completed-bypass", SERVER, function(source, pls, completed, completed + early), p07(initial="completed"), "FR005 completed invoices remain protected")
    yield one("plisio-pending-bypass", SERVER, function(source, pls, paid, early + paid), p07(incoming="pending"), "FR005 non-paid statuses remain protected")

    yield one("aban-missing-pre-verification", SERVER, function(server, aban, pre, ""), p08(), "FR005 before provider verification/payment")
    source = function(server, aban, pre, "")
    handoff = "    result = await abangateway_payment.try_verify_and_finalize(db, invoice)\n"
    yield one("aban-late-after-verification", SERVER, function(source, aban, handoff, handoff + pre), p08(), "FR005 no provider effect before admission")
    yield one("aban-missing-post-verification", SERVER, function(server, aban, post, ""), p08(mode="origin_during_verify"), "FR084 controlled origin eligibility interleaving")
    yield one("aban-stale-invoice-recheck", SERVER, function(server, aban, post, pre), p08(mode="invoice_marked_during_verify"), "FR084 reselect invoice after await")
    yield one("aban-reject-disappeared-legacy", SERVER, function(server, aban, post, post + '    if not current_invoice:\n        return {"status": "ignored"}\n'), p08(mode="invoice_disappears"), "FR081 preserve verified legacy snapshot")

    yield one("callback-skip-order-domain", SERVER, function(server, helper, '    get_conn = getattr(db, "_get_conn", None)', '    if kind == "order":\n        return\n    get_conn = getattr(db, "_get_conn", None)'), p07() + p08(), "FR005 selected order typed domain")
    supply = select("test_composite_miniapp_plisio_reseller", "test_composite_reseller_refused_before_settlement", "product", "dict")
    supply += select("test_composite_miniapp_aban_reseller", "test_composite_reseller_refused_before_settlement", "product", "dict")
    yield one("callback-skip-reseller-domain", SERVER, function(server, helper, '        with get_conn() as conn:\n            is_composite = invoice_is_composite(db, invoice, conn=conn)', '        return'), supply, "FR005 reseller supply before settlement")

    # The helper and shared classifier independently check invoice markers.
    # Neither single removal changes the rule; remove both to test its actual loss.
    edits = {SERVER: function(server, helper, "if row_is_composite(invoice):", "if False:"),
             IDENT: function(ident, "invoice_is_composite", "if row_is_composite(invoice):", "if False:")}
    yield "callback-invoice-marker-combined-loss", edits, p08(mode="invoice_marked_during_verify"), "FR005 explicit invoice marker; redundant checks removed together"
    yield one("classifier-ignore-order-marker", IDENT, function(ident, "_order_is_composite", "if row_is_composite(order):", "if False:"), p07("custom") + p08("custom"), "Findings1 origin purchase marker")
    yield one("classifier-ignore-origin-product", IDENT, function(ident, "_order_is_composite", 'return row_is_composite(_fetch_by_id(db, conn, "products", product_id))', "return False"), p07(mode="origin_product") + p08(mode="origin_product"), "Findings1 originating bank product only")
    yield one("classifier-ignore-custom-product", IDENT, function(ident, "_order_is_composite", '        return row_is_composite(\n            _fetch_by_id(db, conn, "custom_config_products", custom_product_id)\n        )', "        return False"), p07("custom", "origin_product") + p08("test", "origin_product"), "Findings1 originating custom purchase product")
    yield one("classifier-ignore-renewal-target", IDENT, function(ident, "_order_is_composite", 'if _row_get(order, "is_renewal"):', "if False:"), p07() + p08(), "FR005 classify owned renewal target")
    yield one("classifier-ignore-custom-origin", IDENT, function(ident, "_custom_is_composite", 'order_id = _row_get(service, "order_id")', "order_id = None"), p07("custom") + p08("test"), "Findings1 custom/test originating purchase")
    yield one("classifier-ignore-forward-origin", IDENT, function(ident, "_config_is_composite", 'order_id = _row_get(service, "order_id")', "order_id = None"), p07("bank_forward") + p08("bank_forward"), "Findings1 forward bank purchase")
    yield one("classifier-ignore-reverse-origin", IDENT, function(ident, "_config_is_composite", "reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)", "reverse_orders = []"), p07() + p08(), "Findings2 NULL-forward same-owner reverse purchase")
    yield one("classifier-ignore-origin-owner", IDENT, function(ident, "_matching_order_is_composite", 'if _row_get(order, "user_id") != expected_owner_id:', "if False:"), p07(mode="foreign_origin") + p08("custom", "foreign_origin"), "FR084 foreign origin must not taint target")
    yield one("callback-overstrict-legacy", SERVER, function(server, helper, "if row_is_composite(invoice):", "if invoice:"), p07(mode="legacy") + p08(mode="legacy"), "FR081 valid native callback allowed")
    yield one("classifier-overstrict-premigration", IDENT, function(ident, "row_is_composite", 'service_kind = _row_get(row, "service_kind")', 'service_kind = _row_get(row, "service_kind", COMPOSITE_SERVICE_KIND)'), p07(mode="premigration") + p08(mode="premigration"), "FR081 missing service_kind is valid")
    yield one("classifier-overstrict-null-product", IDENT, function(ident, "_order_is_composite", '    if _row_get(order, "is_renewal"):', '    if _row_get(order, "is_renewal") and not _row_get(order, "product_id"):\n        return True\n    if _row_get(order, "is_renewal"):'), p07("custom", "legacy") + p08("custom", "legacy"), "FR081 zero/NULL renewal product is valid")
    yield one("classifier-overstrict-null-forward", IDENT, function(ident, "_config_is_composite", '    product_id = _row_get(service, "product_id")', '    if _row_get(service, "order_id") is None:\n        return True\n    product_id = _row_get(service, "product_id")'), p07(mode="legacy") + p08(mode="legacy"), "FR081 NULL-forward legacy bank remains valid")
    auth = select("test_composite_miniapp_plisio_upstream", "test_auth_parser_and_lookup_controls", "[bad_hash-dict]")
    yield one("plisio-skip-authenticity", SERVER, function(server, pls, "if not plisio_client.verify_callback(_resolve_plisio_key(tenant.db), body):", "if False:"), auth, "FR084 preserve callback HMAC")
    yield one("callback-disclose-reference", SERVER, function(server, helper, 'detail="composite_unsupported"', 'detail=f"composite_unsupported:{invoice[\'ref_id\']}"', count=2), p07() + p08(), "FR084 refusal excludes resource metadata")
    yield one("plisio-lost-repeat-barrier", SERVER, function(server, pls, 'if invoice["status"] == "completed":', "if False:"), p07(mode="legacy"), "FR081 duplicate callback result/effects")
    trace = select("test_composite_provider_callbacks_later", "test_callbacks_later", "[legacy-plisio]")
    yield one("plisio-admission-reorders-public-getter", SERVER, function(server, pls,
        'admission_invoice = _get_callback_invoice_for_admission(db, "plisio", txn_id)',
        'admission_invoice = db.get_crypto_invoice_by_txn(txn_id)'), trace, "FR081 public invoice getter stays after native log")
    trace = select("test_composite_provider_callbacks_later", "test_callbacks_later", "[legacy-abangateway]")
    yield one("aban-recheck-adds-public-getter", SERVER, function(server, aban,
        'current_invoice = _get_callback_invoice_for_admission(db, "abangateway", invoice_id)',
        'current_invoice = db.get_abangateway_invoice_by_invoice_id(invoice_id)'), trace, "FR081 no extra public getter after provider await")
