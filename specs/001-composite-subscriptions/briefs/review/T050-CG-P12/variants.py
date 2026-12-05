"""T050-CG-P12 scratch-only reference & 72 independent rule-based mutants across all 37 callers.

Covers ALL 37 rows of Astra findings.tsv:103-139 + Neon Gap 7:
- handlers_user.py (4): cb_check_card_auto, cb_check_abangateway, cb_check_blupal, cb_check_noapay
- handlers_admin.py (15): cb_check_{abangateway,blupal,noapay}_invoice +
  cb_{admin,view,cancel}_{crypto,abangateway,blupal,noapay}_{payments,invoice}
- miniapp/server.py (6): api_nowpayments_ipn, api_noapay_webhook, api_sms_forwarder_webhook,
  api_card_auto_invoice_status (pre-auth in get_verified_user), api_custom_gateway_webhook,
  api_custom_gateway_return
- database.py (12): {expire_stale,purge_old,cancel_and_delete}_{crypto,abangateway,blupal,noapay}_invoice(s)
"""
from __future__ import annotations

import ast

SOURCES = [
    "handlers_user.py",
    "handlers_admin.py",
    "miniapp/server.py",
    "database.py",
]
EXPECT: dict[str, list[tuple[str, str]]] = {}

TEST_FILE = "tests/integration/test_composite_provider_multiitem_request_text.py"

HELPER_TEMPLATE = '''
def {fn}(db, invoice):
    def composite(row):
        return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"
    rows = []
    if invoice["kind"] == "order":
        order = db.get_order(invoice["ref_id"])
        if order is not None and order["user_id"] == invoice["user_id"]:
            rows.append(order)
            if order["is_renewal"] and order["renewal_target_kind"] == "custom":
                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])
                rows.append(target)
                if target is not None and target["product_id"] is not None:
                    rows.append(db.get_custom_config_product(target["product_id"]))
            elif order["is_renewal"] and order["renewal_target_kind"] == "config":
                target = db.get_config_by_id(order["renewal_target_id"])
                if target is not None and target["assigned_user_id"] == invoice["user_id"]:
                    rows.append(target)
                    rows.append(db.get_product(target["product_id"]))
            elif order["is_custom_config"]:
                if order["custom_product_id"] is not None:
                    rows.append(db.get_custom_config_product(order["custom_product_id"]))
            elif order["product_id"]:
                rows.append(db.get_product(order["product_id"]))
    elif invoice["kind"] == "reseller_request":
        request = db.get_reseller_request(invoice["ref_id"])
        if request is not None and request["user_id"] == invoice["user_id"] and request["supply_model"] == "fixed_product":
            rows.append(request)
            ids = [int(request["supply_product_id"])] if request["supply_product_id"] else []
            text = request["request_text"] or ""
            marker = "[[RESSELLER_SUPPLY_ITEMS:"
            if marker in text:
                import json as _p12_json
                try:
                    raw, _end = _p12_json.JSONDecoder().raw_decode(text.split(marker, 1)[1].lstrip())
                    if isinstance(raw, list):
                        for item in raw:
                            if isinstance(item, dict) and item.get("product_id"):
                                pid = int(item["product_id"])
                                if pid > 0:
                                    ids.append(pid)
                except Exception:
                    pass
            for pid in ids:
                rows.append(db.get_product(pid))
    return any(composite(row) for row in rows)

'''


def once(s: str, a: str, b: str) -> str:
    assert s.count(a) == 1, (a[:120], s.count(a))
    return s.replace(a, b)


def change_fn(src: str, name: str, fn) -> str:
    matches = [
        n
        for n in ast.walk(ast.parse(src))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name
    ]
    assert len(matches) == 1, (name, len(matches))
    node = matches[0]
    lines = src.splitlines(keepends=True)
    out = (
        "".join(lines[: node.lineno - 1])
        + fn("".join(lines[node.lineno - 1 : node.end_lineno]))
        + "".join(lines[node.end_lineno :])
    )
    ast.parse(out)
    return out


def make_variant_helper(fn_name: str, kind: str) -> str:
    base = HELPER_TEMPLATE.format(fn=fn_name)
    if kind == "primary_only":
        return once(base, "if marker in text:", "if False and marker in text:")
    if kind == "broken_decoder":
        old = 'raw, _end = _p12_json.JSONDecoder().raw_decode(text.split(marker, 1)[1].lstrip())'
        new = 'start = text.index(marker) + len(marker); end = text.index("]]", start); raw = _p12_json.loads(text[start:end])'
        return once(base, old, new)
    if kind == "omit_request_kind":
        return once(base, "            rows.append(request)\n", "            rows.append(None)\n")
    if kind == "strict_multiitem":
        return once(
            base,
            "if marker in text:",
            "if marker in text:\n                return True\n            if False and marker in text:",
        )
    if kind == "kind_collision":
        return once(
            base,
            'elif invoice["kind"] == "reseller_request":',
            'elif invoice["kind"] in ("reseller_request", "wallet_topup"):',
        )
    if kind == "nonfixed_strict":
        return once(base, ' and request["supply_model"] == "fixed_product"', "")
    raise ValueError(kind)


# ---- Maintenance SQL builders (exact match to P40/P42/P44/P46 + P12 multi-item) ----

DB_SPECS = {
    "crypto": {
        "table": "crypto_invoices",
        "expire_pred": "status IN ('new','pending') AND expires_at IS NOT NULL AND expires_at < ?",
        "expire_sig": "",
        "expire_clock": "now = datetime.utcnow().isoformat()",
        "expire_val": "now",
        "expire_params": "(now, now, *protected)",
        "purge_pred": "status IN ('completed','expired','cancelled','error','mismatch') AND COALESCE(updated_at, created_at) < ?",
        "cancel_arg": "invoice_id: int",
        "cancel_var": "invoice_id",
    },
    "abangateway": {
        "table": "abangateway_invoices",
        "expire_pred": "status IN ('new','pending') AND expires_at IS NOT NULL AND expires_at < ?",
        "expire_sig": "",
        "expire_clock": "now = datetime.utcnow().isoformat()",
        "expire_val": "now",
        "expire_params": "(now, now, *protected)",
        "purge_pred": "status IN ('completed','expired','cancelled','error') AND COALESCE(updated_at, created_at) < ?",
        "cancel_arg": "id_: int",
        "cancel_var": "id_",
    },
    "blupal": {
        "table": "blupal_invoices",
        "expire_pred": "status IN ('new','pending') AND created_at < ?",
        "expire_sig": ", hours: int = 1",
        "expire_clock": "now = datetime.utcnow().isoformat()\n        cutoff = (datetime.utcnow() - timedelta(hours=hours)).isoformat()",
        "expire_val": "cutoff",
        "expire_params": "(now, cutoff, *protected)",
        "purge_pred": "status IN ('completed','expired','cancelled','error') AND COALESCE(updated_at, created_at) < ?",
        "cancel_arg": "id_: int",
        "cancel_var": "id_",
    },
    "noapay": {
        "table": "noapay_invoices",
        "expire_pred": "status IN ('new','pending','opened') AND created_at < ?",
        "expire_sig": "",
        "expire_clock": "now = datetime.utcnow().isoformat()\n        cutoff = (datetime.utcnow() - timedelta(minutes=65)).isoformat()",
        "expire_val": "cutoff",
        "expire_params": "(now, cutoff, *protected)",
        "purge_pred": "status IN ('completed','expired','rejected') AND COALESCE(updated_at, created_at) < ?",
        "cancel_arg": "id_: int",
        "cancel_var": "id_",
    },
}


def _db_expire_body(p: str) -> str:
    s = DB_SPECS[p]
    return f'''    def expire_stale_{p}_invoices(self{s["expire_sig"]}):
        {s["expire_clock"]}
        with self._get_conn() as conn:
            candidates = conn.execute("SELECT * FROM {s["table"]} WHERE {s["expire_pred"]}", ({s["expire_val"]},)).fetchall()
        protected = [row["id"] for row in candidates if _p12_db_blocked_{p}_expire(self, row)]
        if protected:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported")
        slots = ",".join("?" for _ in protected) or "0"
        with self._get_conn() as conn:
            conn.execute("UPDATE {s["table"]} SET status='expired', updated_at=? WHERE {s["expire_pred"]}" + " AND (id NOT IN (" + slots + "))", {s["expire_params"]})
'''


def _db_purge_body(p: str) -> str:
    s = DB_SPECS[p]
    return f'''    def purge_old_{p}_invoices(self, days: int = 7):
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        with self._get_conn() as conn:
            candidates = conn.execute("SELECT * FROM {s["table"]} WHERE {s["purge_pred"]}", (cutoff,)).fetchall()
        protected = [row["id"] for row in candidates if _p12_db_blocked_{p}_purge(self, row)]
        if protected:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported")
        slots = ",".join("?" for _ in protected) or "0"
        with self._get_conn() as conn:
            conn.execute("DELETE FROM {s["table"]} WHERE {s["purge_pred"]}" + " AND (id NOT IN (" + slots + "))", (cutoff, *protected))
'''


def _db_cancel_body(p: str) -> str:
    s = DB_SPECS[p]
    v = s["cancel_var"]
    return f'''    def cancel_and_delete_{p}_invoice(self, {s["cancel_arg"]}):
        invoice = self.get_{p}_invoice({v})
        if invoice is not None and _p12_db_blocked_{p}_cancel(self, invoice):
            raise ValueError("composite_unsupported")
        with self._get_conn() as conn:
            conn.execute("DELETE FROM {s["table"]} WHERE id=?", ({v},))
'''


def _build_reference(user_src: str, admin_src: str, mini_src: str, db_src: str):
    # ---- 1. handlers_user.py (4 callers) ----
    u_helpers = HELPER_TEMPLATE.format(fn="_p12_user_blocked_base")
    for k in ("card", "abangateway", "blupal", "noapay"):
        u_helpers += f"_p12_user_blocked_{k} = _p12_user_blocked_base\n"
    u_ref = u_helpers + user_src
    u_card_guard = (
        "        if await asyncio.to_thread(_p12_user_blocked_card, db, invoice):\n"
        '            await call.answer("composite_unsupported", show_alert=True)\n'
        "            return\n"
    )
    u_ref = change_fn(
        u_ref,
        "cb_check_card_auto",
        lambda s: once(
            s,
            "        await asyncio.to_thread(db.expire_stale_card_to_card_invoices)",
            u_card_guard + "        await asyncio.to_thread(db.expire_stale_card_to_card_invoices)",
        ),
    )
    u_ack = '        await call.answer("در حال بررسی وضعیت پرداخت...")'
    for p in ("abangateway", "blupal", "noapay"):
        g = (
            f"        if await asyncio.to_thread(_p12_user_blocked_{p}, db, invoice_row):\n"
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            "            return\n"
        )
        u_ref = change_fn(u_ref, f"cb_check_{p}", lambda s, g=g: once(s, u_ack, g + u_ack))

    # ---- 2. handlers_admin.py (15 callers) ----
    a_helpers = HELPER_TEMPLATE.format(fn="_p12_admin_blocked_base")
    for p in ("abangateway", "blupal", "noapay"):
        a_helpers += f"_p12_admin_blocked_check_{p} = _p12_admin_blocked_base\n"
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        for op in ("list", "view", "cancel"):
            a_helpers += f"_p12_admin_blocked_{p}_{op} = _p12_admin_blocked_base\n"
    a_ref = a_helpers + admin_src

    a_ack = '        await call.answer("در حال بررسی...")'
    for p in ("abangateway", "blupal", "noapay"):
        g = (
            f"        if await asyncio.to_thread(_p12_admin_blocked_check_{p}, db, invoice):\n"
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            "            return\n"
        )
        a_ref = change_fn(a_ref, f"cb_check_{p}_invoice", lambda s, g=g: once(s, a_ack, g + a_ack))

    for p in ("crypto", "abangateway", "blupal", "noapay"):
        read_line = f"        invoices = (await asyncio.to_thread(db.get_{p}_invoices, 50))\n"
        flt_list = (
            f"        excluded = [r['id'] for r in invoices if _p12_admin_blocked_{p}_list(db, r)]\n"
            "        if excluded:\n"
            '            logging.getLogger(__name__).warning("composite_unsupported")\n'
            "        invoices = [r for r in invoices if r['id'] not in excluded]\n"
        )
        flt_cancel = (
            f"        excluded = [r['id'] for r in invoices if _p12_admin_blocked_{p}_cancel(db, r)]\n"
            "        if excluded:\n"
            '            logging.getLogger(__name__).warning("composite_unsupported")\n'
            "        invoices = [r for r in invoices if r['id'] not in excluded]\n"
        )
        view_g = (
            f"        if _p12_admin_blocked_{p}_view(db, invoice):\n"
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            "            return\n"
        )
        cancel_g = (
            f"            if _p12_admin_blocked_{p}_cancel(db, invoice):\n"
            '                await call.answer("composite_unsupported", show_alert=True)\n'
            "                return\n"
        )
        del_line = f"            (await asyncio.to_thread(db.cancel_and_delete_{p}_invoice, invoice_id))"
        a_ref = change_fn(a_ref, f"cb_admin_{p}_payments", lambda s, r=read_line, f=flt_list: once(s, r, r + f))
        a_ref = change_fn(a_ref, f"cb_view_{p}_invoice", lambda s, g=view_g: once(s, "        status_text = {", g + "        status_text = {"))
        a_ref = change_fn(
            a_ref,
            f"cb_cancel_{p}_invoice",
            lambda s, d=del_line, g=cancel_g, r=read_line, f=flt_cancel: once(once(s, d, g + d), r, r + f),
        )

    # ---- 3. miniapp/server.py (6 callers + _complete_custom_gateway_payment) ----
    m_helpers = HELPER_TEMPLATE.format(fn="_p12_mini_blocked_base")
    for k in ("ipn", "noapay", "sms", "card_status", "custom_webhook", "custom_return"):
        m_helpers += f"_p12_mini_blocked_{k} = _p12_mini_blocked_base\n"
    m_ref = m_helpers + mini_src

    ipn_g = (
        "        if _p12_mini_blocked_ipn(db, invoice):\n"
        '            raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "api_nowpayments_ipn",
        lambda s: once(s, "        await asyncio.to_thread(\n            db.merge_extra_invoice_meta", ipn_g + "        await asyncio.to_thread(\n            db.merge_extra_invoice_meta"),
    )
    noa_g = (
        "    if _p12_mini_blocked_noapay(db, invoice):\n"
        '        raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "api_noapay_webhook",
        lambda s: once(
            s,
            "    result = await noapay_payment.try_verify_and_finalize(db, invoice)",
            noa_g + "    result = await noapay_payment.try_verify_and_finalize(db, invoice)",
        ),
    )
    sms_g = (
        "    candidate = db.get_pending_card_to_card_invoice_by_amount(amount_toman)\n"
        "    if candidate is not None and _p12_mini_blocked_sms(db, candidate):\n"
        '        raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "api_sms_forwarder_webhook",
        lambda s: once(s, "    invoice = card_to_card_payment.match_and_complete(", sms_g + "    invoice = card_to_card_payment.match_and_complete("),
    )
    auth_g = (
        '    if getattr(request.scope.get("endpoint"), "__name__", "") == "api_card_auto_invoice_status":\n'
        "        try:\n"
        '            selected_id = int(request.path_params.get("invoice_id"))\n'
        "        except (TypeError, ValueError):\n"
        "            selected_id = None\n"
        "        selected_invoice = tenant.db.get_card_to_card_invoice(selected_id) if selected_id is not None else None\n"
        '        if selected_invoice is not None and selected_invoice["user_id"] == tg_user["id"] and _p12_mini_blocked_card_status(tenant.db, selected_invoice):\n'
        '            raise HTTPException(status_code=403, detail="Composite Mini App retrieval is unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "get_verified_user",
        lambda s: once(
            once(s, "def get_verified_user(x_init_data", "def get_verified_user(request: Request, x_init_data"),
            '    tg_user = result["user"]',
            '    tg_user = result["user"]\n' + auth_g,
        ),
    )
    cw_g = (
        "    if _p12_mini_blocked_custom_webhook(db, invoice):\n"
        '        raise HTTPException(403, "composite_unsupported")\n'
    )
    cw_log = (
        "    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n"
        '                          status=str(parsed.get("success")), raw_body=json.dumps(body, ensure_ascii=False))'
    )
    m_ref = change_fn(m_ref, "api_custom_gateway_webhook", lambda s: once(s, cw_log, cw_g + cw_log))
    cr_g = (
        "    if _p12_mini_blocked_custom_return(db, invoice):\n"
        '        raise HTTPException(403, "composite_unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "api_custom_gateway_return",
        lambda s: once(s, "    gw = payment_engine.GenericGateway(config)", cr_g + "    gw = payment_engine.GenericGateway(config)"),
    )
    m_ref = change_fn(
        m_ref,
        "_complete_custom_gateway_payment",
        lambda s: once(
            s,
            '    if invoice["status"] == "completed":',
            "    if _p12_mini_blocked_base(db, invoice):\n"
            '        raise HTTPException(403, "composite_unsupported")\n'
            '    if invoice["status"] == "completed":',
        ),
    )

    # ---- 4. database.py (12 callers) ----
    d_helpers = HELPER_TEMPLATE.format(fn="_p12_db_blocked_base")
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        for op in ("expire", "purge", "cancel"):
            d_helpers += f"_p12_db_blocked_{p}_{op} = _p12_db_blocked_base\n"
    d_ref = d_helpers + db_src
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        d_ref = change_fn(d_ref, f"expire_stale_{p}_invoices", lambda _, p=p: _db_expire_body(p))
        d_ref = change_fn(d_ref, f"purge_old_{p}_invoices", lambda _, p=p: _db_purge_body(p))
        d_ref = change_fn(d_ref, f"cancel_and_delete_{p}_invoice", lambda _, p=p: _db_cancel_body(p))

    return u_ref, a_ref, m_ref, d_ref


def variants(user_src: str, admin_src: str, mini_src: str, db_src: str):
    EXPECT.clear()
    u_ref, a_ref, m_ref, d_ref = _build_reference(user_src, admin_src, mini_src, db_src)
    yield "reference", u_ref, a_ref, m_ref, d_ref

    def node(fn: str, param: str) -> str:
        return f"{TEST_FILE}::{fn}[{param}]"

    # =========================================================================
    # A. 37 independent per-caller primary_only mutants (1 for EVERY caller!)
    # =========================================================================
    # 1. handlers_user.py (4)
    key = "u_card_primary_only"
    mut = make_variant_helper(f"_p12_mut_{key}", "primary_only")
    EXPECT[key] = [(node("test_p12_user_card_auto_multiitem", "secondary_composite"), "p12 cb_check_card_auto must refuse")]
    yield key, mut + once(u_ref, "_p12_user_blocked_card = _p12_user_blocked_base", f"_p12_user_blocked_card = _p12_mut_{key}"), a_ref, m_ref, d_ref

    for p in ("abangateway", "blupal", "noapay"):
        key = f"u_{p}_primary_only"
        mut = make_variant_helper(f"_p12_mut_{key}", "primary_only")
        EXPECT[key] = [(node("test_p12_user_provider_check_multiitem", f"{p}-secondary_composite"), f"p12 cb_check_{p} must refuse")]
        yield key, mut + once(u_ref, f"_p12_user_blocked_{p} = _p12_user_blocked_base", f"_p12_user_blocked_{p} = _p12_mut_{key}"), a_ref, m_ref, d_ref

    # 2. handlers_admin.py check (3)
    for p in ("abangateway", "blupal", "noapay"):
        key = f"a_check_{p}_primary_only"
        mut = make_variant_helper(f"_p12_mut_{key}", "primary_only")
        EXPECT[key] = [(node("test_p12_admin_provider_check_multiitem", f"{p}-secondary_composite"), f"p12 cb_check_{p}_invoice must refuse")]
        yield key, u_ref, mut + once(a_ref, f"_p12_admin_blocked_check_{p} = _p12_admin_blocked_base", f"_p12_admin_blocked_check_{p} = _p12_mut_{key}"), m_ref, d_ref

    # 3. miniapp/server.py (6)
    mini_map = [
        ("ipn", "nowpayments_ipn", "p12 api_nowpayments_ipn must refuse"),
        ("noapay", "noapay_webhook", "p12 api_noapay_webhook must refuse"),
        ("sms", "sms_forwarder", "p12 api_sms_forwarder_webhook must refuse"),
        ("card_status", "card_auto_status", "p12 api_card_auto_invoice_status must refuse"),
        ("custom_webhook", "custom_webhook", "p12 api_custom_gateway_webhook must refuse"),
        ("custom_return", "custom_return", "p12 api_custom_gateway_return must refuse"),
    ]
    for alias, route, reason in mini_map:
        key = f"m_{alias}_primary_only"
        mut = make_variant_helper(f"_p12_mut_{key}", "primary_only")
        EXPECT[key] = [(node("test_p12_miniapp_webhooks_and_status_multiitem", f"{route}-secondary_composite"), reason)]
        yield key, u_ref, a_ref, mut + once(m_ref, f"_p12_mini_blocked_{alias} = _p12_mini_blocked_base", f"_p12_mini_blocked_{alias} = _p12_mut_{key}"), d_ref

    # 4. database.py maintenance (12)
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        for op in ("expire", "purge", "cancel"):
            key = f"d_{p}_{op}_primary_only"
            mut = make_variant_helper(f"_p12_mut_{key}", "primary_only")
            EXPECT[key] = [(node("test_p12_provider_db_maintenance_multiitem", f"{p}-{op}-secondary_composite"), f"p12 {p} {op} must protect")]
            yield key, u_ref, a_ref, m_ref, mut + once(d_ref, f"_p12_db_blocked_{p}_{op} = _p12_db_blocked_base", f"_p12_db_blocked_{p}_{op} = _p12_mut_{key}")

    # 5. handlers_admin.py list/view/cancel (12)
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        for op in ("list", "view", "cancel"):
            key = f"a_{p}_{op}_primary_only"
            mut = make_variant_helper(f"_p12_mut_{key}", "primary_only")
            reason = (
                f"p12 cb_admin_{p}_payments must exclude"
                if op == "list"
                else f"p12 cb_{op}_{p}_invoice must refuse"
            )
            EXPECT[key] = [(node("test_p12_admin_provider_list_view_cancel_multiitem", f"{p}-{op}-secondary_composite"), reason)]
            yield key, u_ref, mut + once(a_ref, f"_p12_admin_blocked_{p}_{op} = _p12_admin_blocked_base", f"_p12_admin_blocked_{p}_{op} = _p12_mut_{key}"), m_ref, d_ref

    # =========================================================================
    # B. Broken legacy decoder, omit_request_kind & anti-over-strict (22)
    # =========================================================================
    # handlers_user.py
    for mkind, mode in [
        ("broken_decoder", "secondary_composite"),
        ("omit_request_kind", "request_only_composite"),
        ("strict_multiitem", "multi_legacy"),
        ("kind_collision", "wallet_collision"),
        ("nonfixed_strict", "nonfixed_secondary"),
    ]:
        key = f"u_{mkind}"
        mut = make_variant_helper(f"_p12_mut_{key}", mkind)
        EXPECT[key] = [(node("test_p12_user_card_auto_multiitem", mode), "")]
        yield key, mut + once(u_ref, "_p12_user_blocked_card = _p12_user_blocked_base", f"_p12_user_blocked_card = _p12_mut_{key}"), a_ref, m_ref, d_ref

    # Extra omit_request_kind on user provider check & admin provider check
    key = "u_aban_omit_request_kind"
    mut = make_variant_helper(f"_p12_mut_{key}", "omit_request_kind")
    EXPECT[key] = [(node("test_p12_user_provider_check_multiitem", "abangateway-request_only_composite"), "p12 cb_check_abangateway must refuse")]
    yield key, mut + once(u_ref, "_p12_user_blocked_abangateway = _p12_user_blocked_base", f"_p12_user_blocked_abangateway = _p12_mut_{key}"), a_ref, m_ref, d_ref

    key = "a_check_aban_omit_request_kind"
    mut = make_variant_helper(f"_p12_mut_{key}", "omit_request_kind")
    EXPECT[key] = [(node("test_p12_admin_provider_check_multiitem", "abangateway-request_only_composite"), "p12 cb_check_abangateway_invoice must refuse")]
    yield key, u_ref, mut + once(a_ref, "_p12_admin_blocked_check_abangateway = _p12_admin_blocked_base", f"_p12_admin_blocked_check_abangateway = _p12_mut_{key}"), m_ref, d_ref

    # handlers_admin.py list/view/cancel
    for mkind, mode in [
        ("broken_decoder", "secondary_composite"),
        ("omit_request_kind", "request_only_composite"),
        ("strict_multiitem", "multi_legacy"),
        ("kind_collision", "wallet_collision"),
        ("nonfixed_strict", "nonfixed_secondary"),
    ]:
        key = f"a_{mkind}"
        mut = make_variant_helper(f"_p12_mut_{key}", mkind)
        EXPECT[key] = [(node("test_p12_admin_provider_list_view_cancel_multiitem", f"crypto-view-{mode}"), "")]
        yield key, u_ref, mut + once(a_ref, "_p12_admin_blocked_crypto_view = _p12_admin_blocked_base", f"_p12_admin_blocked_crypto_view = _p12_mut_{key}"), m_ref, d_ref

    # miniapp/server.py
    for mkind, mode in [
        ("broken_decoder", "secondary_composite"),
        ("omit_request_kind", "request_only_composite"),
        ("strict_multiitem", "multi_legacy"),
        ("kind_collision", "wallet_collision"),
        ("nonfixed_strict", "nonfixed_secondary"),
    ]:
        key = f"m_{mkind}"
        mut = make_variant_helper(f"_p12_mut_{key}", mkind)
        EXPECT[key] = [(node("test_p12_miniapp_webhooks_and_status_multiitem", f"noapay_webhook-{mode}"), "")]
        yield key, u_ref, a_ref, mut + once(m_ref, "_p12_mini_blocked_noapay = _p12_mini_blocked_base", f"_p12_mini_blocked_noapay = _p12_mut_{key}"), d_ref

    # database.py
    for mkind, mode in [
        ("broken_decoder", "secondary_composite"),
        ("omit_request_kind", "request_only_composite"),
        ("strict_multiitem", "multi_legacy"),
        ("kind_collision", "wallet_collision"),
        ("nonfixed_strict", "nonfixed_secondary"),
    ]:
        key = f"d_{mkind}"
        mut = make_variant_helper(f"_p12_mut_{key}", mkind)
        EXPECT[key] = [(node("test_p12_provider_db_maintenance_multiitem", f"crypto-expire-{mode}"), "")]
        yield key, u_ref, a_ref, m_ref, mut + once(d_ref, "_p12_db_blocked_crypto_expire = _p12_db_blocked_base", f"_p12_db_blocked_crypto_expire = _p12_mut_{key}")

    # =========================================================================
    # C. Ordering boundary mutants across all 4 modules (13)
    # =========================================================================
    key = "u_card_late_expiry"
    g = (
        "        if await asyncio.to_thread(_p12_user_blocked_card, db, invoice):\n"
        '            await call.answer("composite_unsupported", show_alert=True)\n'
        "            return\n"
    )
    anchor = "        await asyncio.to_thread(db.expire_stale_card_to_card_invoices)"
    EXPECT[key] = [(node("test_p12_user_card_auto_multiitem", "secondary_composite"), "p12 cb_check_card_auto must refuse")]
    yield key, change_fn(u_ref, "cb_check_card_auto", lambda s: once(s, g + anchor, anchor + "\n" + g)), a_ref, m_ref, d_ref

    key = "u_aban_late_progress"
    g = (
        "        if await asyncio.to_thread(_p12_user_blocked_abangateway, db, invoice_row):\n"
        '            await call.answer("composite_unsupported", show_alert=True)\n'
        "            return\n"
    )
    ack = '        await call.answer("در حال بررسی وضعیت پرداخت...")'
    EXPECT[key] = [(node("test_p12_user_provider_check_multiitem", "abangateway-secondary_composite"), "p12 cb_check_abangateway must refuse")]
    yield key, change_fn(u_ref, "cb_check_abangateway", lambda s: once(s, g + ack, ack + "\n" + g)), a_ref, m_ref, d_ref

    key = "a_check_aban_late_progress"
    g = (
        "        if await asyncio.to_thread(_p12_admin_blocked_check_abangateway, db, invoice):\n"
        '            await call.answer("composite_unsupported", show_alert=True)\n'
        "            return\n"
    )
    ack_a = '        await call.answer("در حال بررسی...")'
    EXPECT[key] = [(node("test_p12_admin_provider_check_multiitem", "abangateway-secondary_composite"), "p12 cb_check_abangateway_invoice must refuse")]
    yield key, u_ref, change_fn(a_ref, "cb_check_abangateway_invoice", lambda s: once(s, g + ack_a, ack_a + "\n" + g)), m_ref, d_ref

    key = "m_ipn_late_merge"
    ipn_g = (
        "        if _p12_mini_blocked_ipn(db, invoice):\n"
        '            raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    ipn_m = (
        "        await asyncio.to_thread(\n"
        '            db.merge_extra_invoice_meta, invoice["id"],\n'
        '            {"payment_id": str(payment_id), "payment_status": str(body.get("payment_status") or "")},\n'
        "        )"
    )
    EXPECT[key] = [(node("test_p12_miniapp_webhooks_and_status_multiitem", "nowpayments_ipn-secondary_composite"), "")]
    yield key, u_ref, a_ref, change_fn(m_ref, "api_nowpayments_ipn", lambda s: once(s, ipn_g + ipn_m, ipn_m + "\n" + ipn_g)), d_ref

    key = "m_noapay_late_verify"
    noa_g = (
        "    if _p12_mini_blocked_noapay(db, invoice):\n"
        '        raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    noa_v = "    result = await noapay_payment.try_verify_and_finalize(db, invoice)"
    EXPECT[key] = [(node("test_p12_miniapp_webhooks_and_status_multiitem", "noapay_webhook-secondary_composite"), "")]
    yield key, u_ref, a_ref, change_fn(m_ref, "api_noapay_webhook", lambda s: once(s, noa_g + noa_v, noa_v + "\n" + noa_g)), d_ref

    key = "m_sms_late_match"
    sms_g = (
        "    candidate = db.get_pending_card_to_card_invoice_by_amount(amount_toman)\n"
        "    if candidate is not None and _p12_mini_blocked_sms(db, candidate):\n"
        '        raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    sms_m = (
        "    invoice = card_to_card_payment.match_and_complete(\n"
        '        db, amount_toman, sender=body.get("sender"), body=body.get("body"),\n'
        '        device_id=body.get("device_id"),\n'
        "    )"
    )
    EXPECT[key] = [(node("test_p12_miniapp_webhooks_and_status_multiitem", "sms_forwarder-secondary_composite"), "")]
    yield key, u_ref, a_ref, change_fn(m_ref, "api_sms_forwarder_webhook", lambda s: once(s, sms_g + sms_m, sms_m + "\n" + sms_g)), d_ref

    key = "m_card_status_after_upsert"
    auth_g = (
        '    if getattr(request.scope.get("endpoint"), "__name__", "") == "api_card_auto_invoice_status":\n'
        "        try:\n"
        '            selected_id = int(request.path_params.get("invoice_id"))\n'
        "        except (TypeError, ValueError):\n"
        "            selected_id = None\n"
        "        selected_invoice = tenant.db.get_card_to_card_invoice(selected_id) if selected_id is not None else None\n"
        '        if selected_invoice is not None and selected_invoice["user_id"] == tg_user["id"] and _p12_mini_blocked_card_status(tenant.db, selected_invoice):\n'
        '            raise HTTPException(status_code=403, detail="Composite Mini App retrieval is unsupported")\n'
    )
    EXPECT[key] = [(node("test_p12_miniapp_webhooks_and_status_multiitem", "card_auto_status-secondary_composite"), "")]
    yield key, u_ref, a_ref, change_fn(
        m_ref,
        "get_verified_user",
        lambda s: once(once(s, auth_g, ""), '    return tg_user["id"], tenant.db, tenant', auth_g + '    return tg_user["id"], tenant.db, tenant'),
    ), d_ref

    key = "m_custom_webhook_late_log"
    cw_g = (
        "    if _p12_mini_blocked_custom_webhook(db, invoice):\n"
        '        raise HTTPException(403, "composite_unsupported")\n'
    )
    cw_log = (
        "    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n"
        '                          status=str(parsed.get("success")), raw_body=json.dumps(body, ensure_ascii=False))'
    )
    EXPECT[key] = [(node("test_p12_miniapp_webhooks_and_status_multiitem", "custom_webhook-secondary_composite"), "")]
    yield key, u_ref, a_ref, change_fn(m_ref, "api_custom_gateway_webhook", lambda s: once(s, cw_g + cw_log, cw_log + "\n" + cw_g)), d_ref

    key = "m_custom_return_late_verify"
    cr_g = (
        "    if _p12_mini_blocked_custom_return(db, invoice):\n"
        '        raise HTTPException(403, "composite_unsupported")\n'
    )
    EXPECT[key] = [(node("test_p12_miniapp_webhooks_and_status_multiitem", "custom_return-secondary_composite"), "")]
    yield key, u_ref, a_ref, change_fn(
        m_ref,
        "api_custom_gateway_return",
        lambda s: once(once(s, cr_g, ""), "    return HTMLResponse(\n", cr_g + "    return HTMLResponse(\n"),
    ), d_ref

    key = "d_crypto_expire_late"
    EXPECT[key] = [(node("test_p12_provider_db_maintenance_multiitem", "crypto-expire-secondary_composite"), "p12 crypto expire must protect")]
    yield key, u_ref, a_ref, m_ref, change_fn(
        d_ref,
        "expire_stale_crypto_invoices",
        lambda s: once(s, '" AND (id NOT IN ("', '" AND (1 OR id NOT IN ("'),
    )

    key = "d_crypto_cancel_late_delete"
    cg = (
        "        if invoice is not None and _p12_db_blocked_crypto_cancel(self, invoice):\n"
        '            raise ValueError("composite_unsupported")\n'
    )
    cd = (
        "        with self._get_conn() as conn:\n"
        '            conn.execute("DELETE FROM crypto_invoices WHERE id=?", (invoice_id,))'
    )
    EXPECT[key] = [(node("test_p12_provider_db_maintenance_multiitem", "crypto-cancel-secondary_composite"), "p12 crypto cancel must protect")]
    yield key, u_ref, a_ref, m_ref, change_fn(d_ref, "cancel_and_delete_crypto_invoice", lambda s: once(s, cg + cd, cd + "\n" + cg))

    key = "a_crypto_list_late_filter"
    flt = (
        "        excluded = [r['id'] for r in invoices if _p12_admin_blocked_crypto_list(db, r)]\n"
        "        if excluded:\n"
        '            logging.getLogger(__name__).warning("composite_unsupported")\n'
        "        invoices = [r for r in invoices if r['id'] not in excluded]\n"
    )
    EXPECT[key] = [(node("test_p12_admin_provider_list_view_cancel_multiitem", "crypto-list-secondary_composite"), "p12 cb_admin_crypto_payments must exclude")]
    yield key, u_ref, change_fn(
        a_ref,
        "cb_admin_crypto_payments",
        lambda s: once(once(s, flt, ""), "        await call.answer()\n", "        await call.answer()\n" + flt),
    ), m_ref, d_ref

    key = "a_crypto_cancel_late_delete"
    acg = (
        "            if _p12_admin_blocked_crypto_cancel(db, invoice):\n"
        '                await call.answer("composite_unsupported", show_alert=True)\n'
        "                return\n"
    )
    acd = "            (await asyncio.to_thread(db.cancel_and_delete_crypto_invoice, invoice_id))"
    EXPECT[key] = [(node("test_p12_admin_provider_list_view_cancel_multiitem", "crypto-cancel-secondary_composite"), "p12 cb_cancel_crypto_invoice must refuse")]
    yield key, u_ref, change_fn(a_ref, "cb_cancel_crypto_invoice", lambda s: once(s, acg + acd, acd + "\n" + acg.rstrip())), m_ref, d_ref
