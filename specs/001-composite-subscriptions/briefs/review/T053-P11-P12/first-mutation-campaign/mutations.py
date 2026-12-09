"""Deterministic edits of the actual P11/P12 production guards, never test code."""
import ast

SERVER = "miniapp/server.py"
WEB = "admin_panel/server.py"
IDENT = "composite/identification.py"
DB = "database.py"
SOURCES = [SERVER, WEB, IDENT, DB]


def function(source, name, old, new, count=1):
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(nodes) == 1, (name, len(nodes))
    node = nodes[0]
    lines = source.splitlines(True)
    part = "".join(lines[node.lineno - 1:node.end_lineno])
    assert part.count(old) == count, (name, old, part.count(old), count)
    return "".join(lines[:node.lineno - 1]) + part.replace(old, new) + "".join(lines[node.end_lineno:])


def owner11(route="noapay", target="bank_reverse", mode="origin_order"):
    return [f"tests/integration/test_composite_t053_p11_callback_origins.py::test_callback_origin_admission[{route}-{target}-{mode}-dict]"]


def fresh(boundary):
    return [f"tests/integration/test_composite_t053_p11_callback_origins.py::test_callback_fresh_metadata_boundaries[{boundary}-dict]"]


def owner12(name, mode):
    return [f"tests/integration/test_composite_t053_p12_reseller_supply.py::{name}[{mode}-dict]"]


def variants(baseline):
    s, w, i, d = (baseline[p] for p in SOURCES)
    def one(name, path, source, tests, rule):
        return name, {path: source}, tests, rule
    admit = "    _admit_callback_invoice(db, invoice)\n"
    post = "    _admit_callback_invoice(db, current_invoice or invoice)\n"
    fn = "api_noapay_webhook"
    yield one("noapay-missing-entry", SERVER, function(s, fn, admit, ""), owner11(), "Findings1–2: before provider verification")
    late = function(s, fn, admit, "")
    line = "    result = await noapay_payment.try_verify_and_finalize(db, invoice)\n"
    yield one("noapay-late-after-verify", SERVER, function(late, fn, line, line + admit), owner11(), "FR005: entry precedes provider effect")
    yield one("noapay-missing-recheck", SERVER, function(s, fn, post, ""), ["tests/integration/test_composite_t053_p11_callback_origins.py::test_noapay_recheck_after_provider_await[bank_reverse]"], "Findings1–2: origin changes during provider await")
    yield one("noapay-stale-invoice", SERVER, function(s, fn, post, admit), fresh("noapay_invoice_marked"), "FR005: reread invoice marker after await")
    yield one("noapay-ignore-engine-refusal", SERVER, function(s, fn, '    if result == "error:composite_unsupported":\n        raise HTTPException(status_code=403, detail="composite_unsupported")\n', ""), fresh("noapay_error_result"), "FR005: propagate engine refusal before log")
    yield one("noapay-reject-disappeared-legacy", SERVER, function(s, fn, post, '    if current_invoice is None:\n        raise HTTPException(status_code=403, detail="composite_unsupported")\n' + post), fresh("noapay_invoice_disappears"), "FR081: native disappeared-row legacy handoff remains allowed")
    yield one("noapay-extra-public-getter", SERVER, function(s, fn, 'current_invoice = _read_invoice_row_for_admission(db, "noapay", invoice_token)', 'current_invoice = db.get_noapay_invoice_by_token(invoice_token)'), ["tests/integration/test_composite_provider_callbacks_later.py::test_callbacks_later[legacy-noapay]"], "FR081: public getter observation order")

    fn = "api_nowpayments_ipn"
    line = "        await asyncio.to_thread(_admit_callback_invoice, db, invoice)\n"
    yield one("ipn-missing-entry", SERVER, function(s, fn, line, ""), owner11("ipn"), "FR005: before metadata write")
    late = function(s, fn, line, "")
    yield one("ipn-late-after-meta", SERVER, function(late, fn, '    return {"ok": True}', line + '    return {"ok": True}'), owner11("ipn"), "FR005: late check cannot undo metadata effect")

    fn = "api_sms_forwarder_webhook"
    early = "    if candidate:\n        _admit_callback_invoice(db, candidate)\n"
    yield one("sms-missing-entry", SERVER, function(s, fn, early, ""), owner11("sms"), "FR005: before matcher and global expiry")
    late = function(s, fn, early, "")
    yield one("sms-late-after-match", SERVER, function(late, fn, '    if not invoice:\n', early + '    if not invoice:\n'), owner11("sms"), "FR005: matcher must not run for protected selection")
    yield one("sms-missing-fresh-recheck", SERVER, function(s, fn, post, ""), fresh("sms_origin_after_match"), "FR005: matcher handoff must recheck before log/fulfillment")
    yield one("sms-no-error-translation", SERVER, function(s, fn, '        if str(exc) == "composite_unsupported":', '        if False:'), fresh("sms_origin_before_match"), "FR005: race refusal maps to HTTP403")

    fn = "_require_card_auto_status_user"
    line = '    _select_legacy_card_auto_invoice_owned(db, invoice_id, tg_user["id"])\n'
    yield one("status-missing-before-auth", SERVER, function(s, fn, line, ""), owner11("status"), "FR005: signed status refusal before auth sequence write")
    late = function(s, fn, line, "")
    yield one("status-late-after-auth", SERVER, function(late, fn, '    return _persist_verified_user(tenant, tg_user)', '    auth = _persist_verified_user(tenant, tg_user)\n' + line + '    return auth'), owner11("status"), "FR005: auth write cannot precede refusal")
    yield one("status-no-post-expiry-check", SERVER, function(s, "api_card_auto_invoice_status", '    _admit_callback_invoice(db, invoice, detail="Composite Mini App retrieval is unsupported")\n', ""), fresh("status_origin_after_expiry"), "FR005: current eligibility before status publication")
    controls = sum((owner11(route, mode="premigration") for route in ("noapay", "ipn", "sms", "status")), [])
    yield one("callbacks-overstrict-legacy", SERVER, function(s, "_admit_callback_invoice", '    if not invoice:\n        return', '    if invoice:\n        raise HTTPException(status_code=403, detail=detail)\n    if not invoice:\n        return'), controls, "FR081: all four callbacks allow pre-migration rows")

    # Shared proof used by these real callbacks: forward, NULL-forward reverse, custom/test origins, owner scope.
    yield one("classifier-no-bank-reverse", IDENT, function(i, "_fetch_orders_by_config_id", '    if config_id is None:', '    if True:'), sum((owner11(route) for route in ("noapay", "ipn", "sms", "status")), []), "Findings1–2: NULL-forward reverse orders.config_id proof on all remaining entries")
    yield one("classifier-no-bank-forward", IDENT, function(i, "_config_is_composite", '    if order_id is not None and order_id not in visited_order_ids:', '    if False:'), owner11(target="bank_forward"), "Findings1–2: forward originating purchase proof")
    yield one("classifier-no-custom-origin", IDENT, function(i, "_custom_is_composite", '    order_id = _row_get(service, "order_id")', '    return False\n    order_id = _row_get(service, "order_id")'), sum((owner11(target=target) for target in ("custom", "test")), []), "Findings1–2: custom and test originating purchase proof")
    yield one("classifier-ignore-origin-owner", IDENT, function(i, "_matching_order_is_composite", '    if _row_get(order, "user_id") != expected_owner_id:', '    if False:'), owner11(mode="foreign_origin"), "FR081: foreign originating purchase cannot block owned legacy service")
    yield one("classifier-ignore-origin-product", IDENT, function(i, "_order_is_composite", '    return row_is_composite(_fetch_by_id(db, conn, "products", product_id))', '    return False'), owner11(mode="origin_product"), "Findings1–2: originating product as sole discriminator")

    f3 = ["tests/integration/test_composite_t053_p11_callback_origins.py::test_signed_ordinary_status_finding3[same_conn-secondary_composite]"]
    fn = "_guarded_bulk_invoice_write"
    yield one("finding3-no-bulk-classifier", DB, function(d, fn, '                if invoice_is_composite(None, row, conn=conn):', '                if False:'), f3, "Finding3: another owner's protected secondary-item invoice status/updated_at")
    broad = function(d, fn, 'f"WHERE {where_sql} AND id IN ({placeholders})",\n                        (new_status, now, *where_params, *chunk),', 'f"WHERE {where_sql}",\n                        (new_status, now, *where_params),')
    yield one("finding3-broad-post-enumeration-update", DB, broad, f3, "Finding3: post-enumeration eligibility race retains candidate ID scope")
    yield one("finding3-overstrict-expiry", DB, function(d, fn, '                if invoice_is_composite(None, row, conn=conn):', '                if True:'), f3, "Finding3/FR081: ordinary signed caller and sibling still expire to manual_review")

    fn = "_build_reseller_self_config"
    yield one("selfbuild-no-explicit-marker", WEB, function(w, fn, '        if row_is_composite(product):', '        if False:'), owner12("test_direct_web_builder_admission", "row"), "T053 explicit self-build obligation: before all effects")
    yield one("selfbuild-no-main-marker", WEB, function(w, fn, '            if row_is_composite(main_product):', '            if False:'), owner12("test_direct_web_builder_admission", "main"), "FR005: main-store product marker cannot be hidden by passed legacy projection")
    start = '    if product is not None:\n'
    end = '    if volume_gb < 0:\n'
    block = w[w.index(start, w.index('async def '+fn)):w.index(end, w.index('async def '+fn))]
    late = function(w, fn, block, "")
    yield one("selfbuild-late-after-prefix", WEB, function(late, fn, '    username = username.strip()\n', block + '    username = username.strip()\n'), owner12("test_direct_web_builder_admission", "row"), "FR005: prefix generation must follow admission")
    yield one("selfbuild-overstrict-volume", WEB, function(w, fn, start, '    if product is None:\n        raise HTTPException(403, "composite_unsupported")\n'+start), owner12("test_direct_web_builder_admission", "volume"), "FR081: ordinary volume credit build allowed")
    yield one("selfbuild-overstrict-premigration", WEB, function(w, fn, start, '    if product is not None and not row_is_composite(product):\n        raise HTTPException(403, "composite_unsupported")\n'+start), owner12("test_direct_web_builder_admission", "premigration"), "FR081: missing discriminator legacy build allowed")

    fn = "_require_reseller_overview_user"
    line = '    _select_legacy_reseller_overview(tg_user["id"], tenant)\n'
    overview = ["tests/integration/test_composite_miniapp_customer_gets.py::test_customer_get[composite-overview]"]
    yield one("overview-no-before-auth", SERVER, function(s, fn, line, ""), overview, "FR005: overview before tenant auth write")
    late = function(s, fn, line, "")
    yield one("overview-late-after-auth", SERVER, function(late, fn, '    return _persist_verified_user(tenant, tg_user)', '    auth = _persist_verified_user(tenant, tg_user)\n' + line + '    return auth'), overview, "FR005: auth write cannot precede overview refusal")
    yield one("overview-ignore-zero-configured", SERVER, function(s, "_admit_reseller_overview_selection", '    if _row_field(supply, "model") == "fixed_product" and _product_is_composite(_row_field(supply, "product_id")):', '    if False:'), ["tests/integration/test_composite_miniapp_customer_gets.py::test_overview_configured_zero_balance[composite]"], "FR005: configured fixed product protected at zero balance")
    yield one("overview-ignore-retained-inventory", SERVER, function(s, "_admit_reseller_overview_selection", '        if row_is_composite(item) or _product_is_composite(_row_field(item, "product_id")):', '        if False:'), ["tests/integration/test_composite_reseller_supply_native_guards.py::test_native_reseller_overview_retained_composite_inventory_refused[volume_credit_retained_positive_composite]"], "FR005: positive retained inventory protected under volume_credit")
    yield one("overview-overstrict-foreign", SERVER, function(s, "_select_legacy_reseller_overview", '        if not rb or int(rb["owner_telegram_id"]) != tg_id:\n            return None', '        if not rb or int(rb["owner_telegram_id"]) != tg_id:\n            raise HTTPException(403, "composite_unsupported")'), ["tests/integration/test_composite_miniapp_customer_gets.py::test_foreign_overview_no_composite_disclosure"], "SC012: foreign selector opacity")
    yield one("overview-overstrict-legacy", SERVER, function(s, "_admit_reseller_overview_selection", '    if row_is_composite(supply):', '    if True:'), ["tests/integration/test_composite_miniapp_customer_gets.py::test_customer_get[legacy-overview]"], "FR081: ordinary fixed overview allowed")

    fn = "_complete_reseller_gateway_payment"
    start = '    if row_is_composite(invoice):\n'
    end = '    if not await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id):\n'
    block = s[s.index(start, s.index('async def '+fn)):s.index(end, s.index('async def '+fn))]
    no_guard = '    request_id = int(invoice["ref_id"])\n'
    yield one("reseller-missing-entry", SERVER, function(s, fn, block, no_guard), owner12("test_direct_reseller_settlement_admission", "secondary"), "FR005: direct settlement guard independent of DB protection")
    late = function(s, fn, block, no_guard)
    yield one("reseller-late-after-sql", SERVER, function(late, fn, '        return False\n    req =', '        return False\n'+block+'    req ='), owner12("test_direct_reseller_settlement_admission", "secondary"), "FR005: settlement SQL cannot precede admission")
    yield one("reseller-no-invoice-marker", SERVER, function(s, fn, start, '    if False:\n'), owner12("test_direct_reseller_settlement_admission", "invoice"), "FR005: explicit invoice marker independent of ordinary typed reference")
    yield one("reseller-overstrict-nonfixed", SERVER, function(s, fn, start, '    if True:\n'), owner12("test_direct_reseller_settlement_admission", "nonfixed"), "FR081: nonfixed secondary markers not in fixed-supply namespace")
