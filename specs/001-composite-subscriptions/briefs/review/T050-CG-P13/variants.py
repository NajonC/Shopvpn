"""T050-CG-P13 scratch-only reference & 100 independent rule-based mutants across all 52 callers.

Closes ALL 52 rows of Astra findings.tsv:9,183-185,190-237:
- Group A (1): renewal_engine.py:20 execute_renewal
- Group B (3): miniapp/server.py:1952,2226,3463 api_{abangateway,blupal,plisio}_webhook
- Group C (4): admin_panel/server.py:2241,2358 api_{approve,reject}_order; handlers_admin.py:1777,1977 cb_order_{approve,reject}
- Group D (7): miniapp/server.py:1848,1910,2184,2454,2564,3183,3310 (P33 order invoice routes)
- Group E (37): all 37 _p34_blocked_invoice callers across handlers_user.py, handlers_admin.py, miniapp/server.py, database.py
"""
from __future__ import annotations

import ast

SOURCES = [
    "renewal_engine.py",
    "admin_panel/server.py",
    "handlers_admin.py",
    "handlers_user.py",
    "miniapp/server.py",
    "database.py",
]
EXPECT: dict[str, list[tuple[str, str]]] = {}

TEST_FILE = "tests/integration/test_composite_renewal_origin_and_webhook_guards.py"

# Shared reusable order+invoice composite classifier template (with configurable knobs for clean mutation).
ORDER_HELPER_TEMPLATE = '''
def {fn}(db, order, owner_id=None, *, check_custom_orig=True, check_pool_orig=True, check_new_prod=True, check_renewal_prod=True, strict_cross_owner=False, strict_null_orig=False, wrong_new_ns=False):
    def _comp(row):
        return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"
    if order is None:
        return False
    uid = owner_id if owner_id is not None else order["user_id"]
    if _comp(order):
        return True
    if order["is_renewal"] and order["renewal_target_kind"] == "custom":
        target = db.get_custom_config_owned(order["renewal_target_id"], uid)
        if _comp(target):
            return True
        if target is not None:
            if check_renewal_prod and target["product_id"] is not None:
                src = target["source"] if "source" in target.keys() else "custom_config"
                prod = db.get_test_config_plan(target["product_id"]) if src == "test" else db.get_custom_config_product(target["product_id"])
                if _comp(prod):
                    return True
            if check_custom_orig:
                orig_id = target["order_id"] if "order_id" in target.keys() else None
                if orig_id is None and strict_null_orig:
                    return True
                if orig_id:
                    orig = db.get_order(orig_id)
                    if orig is not None and (strict_cross_owner or orig["user_id"] == uid):
                        if _comp(orig):
                            return True
                        if orig["product_id"] and _comp(db.get_product(orig["product_id"])):
                            return True
    elif order["is_renewal"] and order["renewal_target_kind"] == "config":
        target = db.get_config_by_id(order["renewal_target_id"])
        if target is not None and target["assigned_user_id"] == uid:
            if _comp(target):
                return True
            if target["product_id"] and _comp(db.get_product(target["product_id"])):
                return True
            if check_pool_orig:
                orig_id = target["order_id"] if "order_id" in target.keys() else None
                if orig_id is None and strict_null_orig:
                    return True
                if orig_id:
                    orig = db.get_order(orig_id)
                    if orig is not None and (strict_cross_owner or orig["user_id"] == uid):
                        if _comp(orig):
                            return True
                        if orig["product_id"] and _comp(db.get_product(orig["product_id"])):
                            return True
    elif order["is_custom_config"]:
        if check_new_prod and order["custom_product_id"] is not None:
            prod = db.get_product(order["custom_product_id"]) if wrong_new_ns else db.get_custom_config_product(order["custom_product_id"])
            if _comp(prod):
                return True
    elif order["product_id"]:
        if _comp(db.get_product(order["product_id"])):
            return True
    return False

'''

INVOICE_HELPER_TEMPLATE = '''
def {fn}(db, invoice, **order_kw):
    def _comp(row):
        return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"
    if invoice is None:
        return False
    if invoice["kind"] == "order":
        order = db.get_order(invoice["ref_id"])
        if order is not None:
            return {order_fn}(db, order, order["user_id"], **order_kw)
    elif invoice["kind"] == "reseller_request":
        request = db.get_reseller_request(invoice["ref_id"])
        if request is not None and request["user_id"] == invoice["user_id"] and request["supply_model"] == "fixed_product":
            if _comp(request):
                return True
            ids = [int(request["supply_product_id"])] if request["supply_product_id"] else []
            text = request["request_text"] or ""
            marker = "[[RESSELLER_SUPPLY_ITEMS:"
            if marker in text:
                import json as _p13_json
                try:
                    raw, _end = _p13_json.JSONDecoder().raw_decode(text.split(marker, 1)[1].lstrip())
                    if isinstance(raw, list):
                        for item in raw:
                            if isinstance(item, dict) and item.get("product_id"):
                                pid = int(item["product_id"])
                                if pid > 0:
                                    ids.append(pid)
                except Exception:
                    pass
            for pid in ids:
                if _comp(db.get_product(pid)):
                    return True
    return False

'''

P33_BINDINGS = {
    "crypto": "api_order_crypto_invoice",
    "abangateway": "api_order_abangateway_invoice",
    "blupal": "api_order_blupal_invoice",
    "noapay": "api_order_noapay_invoice",
    "extra": "api_order_extra_gateway_invoice",
    "custom": "api_order_custom_gateway_invoice",
    "card_auto": "api_order_card_auto_invoice",
}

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


def _db_expire_body(p: str) -> str:
    s = DB_SPECS[p]
    return f'''    def expire_stale_{p}_invoices(self{s["expire_sig"]}):
        {s["expire_clock"]}
        with self._get_conn() as conn:
            candidates = conn.execute("SELECT * FROM {s["table"]} WHERE {s["expire_pred"]}", ({s["expire_val"]},)).fetchall()
        protected = [row["id"] for row in candidates if _p13_db_blocked_{p}_expire(self, row)]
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
        protected = [row["id"] for row in candidates if _p13_db_blocked_{p}_purge(self, row)]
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
        if invoice is not None and _p13_db_blocked_{p}_cancel(self, invoice):
            raise ValueError("composite_unsupported")
        with self._get_conn() as conn:
            conn.execute("DELETE FROM {s["table"]} WHERE id=?", ({v},))
'''


def _build_reference(ren_src: str, web_src: str, admin_src: str, user_src: str, mini_src: str, db_src: str):
    # ---- 0. renewal_engine.py (Group A) ----
    r_ref = ORDER_HELPER_TEMPLATE.format(fn="_p13_engine_order_blocked") + ren_src
    r_guard = (
        '    if _p13_engine_order_blocked(db, order):\n'
        '        raise RenewalError("Unsupported composite legacy renewal")\n'
    )
    r_ref = change_fn(r_ref, "execute_renewal", lambda s: once(s, '    kind = order["renewal_target_kind"]', r_guard + '    kind = order["renewal_target_kind"]'))

    # ---- 1. admin_panel/server.py (Group C web_approve, web_reject) ----
    w_helpers = ORDER_HELPER_TEMPLATE.format(fn="_p13_web_order_blocked_base")
    w_helpers += "_p13_web_approve_blocked = _p13_web_order_blocked_base\n"
    w_helpers += "_p13_web_reject_blocked = _p13_web_order_blocked_base\n"
    w_ref = w_helpers + web_src
    w_app_g = (
        "    if await asyncio.to_thread(_p13_web_approve_blocked, db, order):\n"
        '        raise HTTPException(403, "Unsupported composite legacy review")\n'
    )
    w_rej_g = (
        "    if await asyncio.to_thread(_p13_web_reject_blocked, db, order):\n"
        '        raise HTTPException(403, "Unsupported composite legacy review")\n'
    )
    w_ref = change_fn(
        w_ref,
        "api_approve_order",
        lambda s: once(s, '    if not order or order["status"] != "pending":', '    if not order:\n        raise HTTPException(400, "سفارش یافت نشد یا قبلاً بررسی شده.")\n' + w_app_g + '    if order["status"] != "pending":'),
    )
    w_ref = change_fn(
        w_ref,
        "api_reject_order",
        lambda s: once(s, '    if not order or order["status"] != "pending":', '    if not order:\n        raise HTTPException(400, "سفارش یافت نشد یا قبلاً بررسی شده.")\n' + w_rej_g + '    if order["status"] != "pending":'),
    )

    # ---- 2. handlers_admin.py (Group C tg_approve, tg_reject + Group E 15 admin callbacks) ----
    a_helpers = (
        ORDER_HELPER_TEMPLATE.format(fn="_p13_admin_order_blocked_base")
        + INVOICE_HELPER_TEMPLATE.format(fn="_p13_admin_inv_blocked_base", order_fn="_p13_admin_order_blocked_base")
    )
    a_helpers += "_p13_tg_approve_blocked = _p13_admin_order_blocked_base\n"
    a_helpers += "_p13_tg_reject_blocked = _p13_admin_order_blocked_base\n"
    for p in ("abangateway", "blupal", "noapay"):
        a_helpers += f"_p13_admin_blocked_check_{p} = _p13_admin_inv_blocked_base\n"
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        for op in ("list", "view", "cancel"):
            a_helpers += f"_p13_admin_blocked_{p}_{op} = _p13_admin_inv_blocked_base\n"
    a_ref = a_helpers + admin_src

    tg_app_g = (
        "        if await asyncio.to_thread(_p13_tg_approve_blocked, db, order):\n"
        '            await call.answer("Unsupported composite legacy review", show_alert=True)\n'
        "            return\n"
    )
    tg_rej_g = (
        "        if await asyncio.to_thread(_p13_tg_reject_blocked, db, order):\n"
        '            await call.answer("Unsupported composite legacy review", show_alert=True)\n'
        "            return\n"
    )
    a_ref = change_fn(a_ref, "cb_order_approve", lambda s: once(s, '        if order["status"] != "pending":', tg_app_g + '        if order["status"] != "pending":'))
    a_ref = change_fn(a_ref, "cb_order_reject", lambda s: once(s, '        if order["status"] != "pending":', tg_rej_g + '        if order["status"] != "pending":'))

    a_ack = '        await call.answer("در حال بررسی...")'
    for p in ("abangateway", "blupal", "noapay"):
        g = (
            f"        if await asyncio.to_thread(_p13_admin_blocked_check_{p}, db, invoice):\n"
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            "            return\n"
        )
        a_ref = change_fn(a_ref, f"cb_check_{p}_invoice", lambda s, g=g: once(s, a_ack, g + a_ack))

    for p in ("crypto", "abangateway", "blupal", "noapay"):
        read_line = f"        invoices = (await asyncio.to_thread(db.get_{p}_invoices, 50))\n"
        flt_list = (
            f"        excluded = [r['id'] for r in invoices if _p13_admin_blocked_{p}_list(db, r)]\n"
            "        if excluded:\n"
            '            logging.getLogger(__name__).warning("composite_unsupported")\n'
            "        invoices = [r for r in invoices if r['id'] not in excluded]\n"
        )
        flt_cancel = (
            f"        excluded = [r['id'] for r in invoices if _p13_admin_blocked_{p}_cancel(db, r)]\n"
            "        if excluded:\n"
            '            logging.getLogger(__name__).warning("composite_unsupported")\n'
            "        invoices = [r for r in invoices if r['id'] not in excluded]\n"
        )
        view_g = (
            f"        if _p13_admin_blocked_{p}_view(db, invoice):\n"
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            "            return\n"
        )
        cancel_g = (
            f"            if _p13_admin_blocked_{p}_cancel(db, invoice):\n"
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

    # ---- 3. handlers_user.py (Group E 4 user status callbacks) ----
    u_helpers = (
        ORDER_HELPER_TEMPLATE.format(fn="_p13_user_order_blocked_base")
        + INVOICE_HELPER_TEMPLATE.format(fn="_p13_user_inv_blocked_base", order_fn="_p13_user_order_blocked_base")
    )
    for k in ("card", "abangateway", "blupal", "noapay"):
        u_helpers += f"_p13_user_blocked_{k} = _p13_user_inv_blocked_base\n"
    u_ref = u_helpers + user_src
    u_card_guard = (
        "        if await asyncio.to_thread(_p13_user_blocked_card, db, invoice):\n"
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
            f"        if await asyncio.to_thread(_p13_user_blocked_{p}, db, invoice_row):\n"
            '            await call.answer("composite_unsupported", show_alert=True)\n'
            "            return\n"
        )
        u_ref = change_fn(u_ref, f"cb_check_{p}", lambda s, g=g: once(s, u_ack, g + u_ack))

    # ---- 4. miniapp/server.py (Group B 3 webhooks + Group D 7 P33 routes + Group E 6 routes) ----
    m_helpers = (
        ORDER_HELPER_TEMPLATE.format(fn="_p13_mini_order_blocked_base")
        + INVOICE_HELPER_TEMPLATE.format(fn="_p13_mini_inv_blocked_base", order_fn="_p13_mini_order_blocked_base")
    )
    for gw in ("abangateway", "blupal", "plisio"):
        m_helpers += f"_p13_wh_blocked_{gw} = _p13_mini_inv_blocked_base\n"
    for b in P33_BINDINGS:
        m_helpers += f"_p13_p33_order_blocked_{b} = _p13_mini_order_blocked_base\n"
    for k in ("ipn", "noapay", "sms", "card_status", "custom_webhook", "custom_return"):
        m_helpers += f"_p13_mini_blocked_{k} = _p13_mini_inv_blocked_base\n"
    m_helpers += '''
def _p13_p33_require(db, oid, actor, check_fn, reason="composite_unsupported", *, allow_foreign=False):
    order = db.get_order(oid)
    if order is None or order["status"] != "pending":
        return
    if not allow_foreign and order["user_id"] != actor:
        return
    if check_fn(db, order, order["user_id"]):
        raise HTTPException(403, reason)

'''
    m_ref = m_helpers + mini_src

    # Group B: api_abangateway_webhook, api_blupal_webhook, api_plisio_webhook
    for gw in ("abangateway", "blupal"):
        wh_g = (
            f"    if _p13_wh_blocked_{gw}(db, invoice):\n"
            '        raise HTTPException(403, "composite_unsupported")\n'
        )
        anchor = f"    result = await {gw}_payment.try_verify_and_finalize(db, invoice)"
        m_ref = change_fn(m_ref, f"api_{gw}_webhook", lambda s, a=anchor, g=wh_g: once(s, a, g + a))

    plisio_g = (
        "    _p13_plisio_inv = db.get_crypto_invoice_by_txn(txn_id)\n"
        "    if _p13_plisio_inv is not None and _p13_wh_blocked_plisio(db, _p13_plisio_inv):\n"
        '        raise HTTPException(403, "composite_unsupported")\n'
    )
    plisio_anchor = '    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,'
    m_ref = change_fn(m_ref, "api_plisio_webhook", lambda s: once(s, plisio_anchor, plisio_g + plisio_anchor))

    # Group D (P33) + Group E (card_auto_status) in get_verified_user
    p33_checks = '    _p13_op = getattr(request.scope.get("endpoint"), "__name__", "")\n'
    for b, ep in P33_BINDINGS.items():
        p33_checks += (
            f'    if _p13_op == {ep!r}:\n'
            f'        _p13_p33_require(tenant.db, int(request.path_params["order_id"]), tg_user["id"], _p13_p33_order_blocked_{b})\n'
        )
    card_stat_g = (
        '    if _p13_op == "api_card_auto_invoice_status":\n'
        "        try:\n"
        '            selected_id = int(request.path_params.get("invoice_id"))\n'
        "        except (TypeError, ValueError):\n"
        "            selected_id = None\n"
        "        selected_invoice = tenant.db.get_card_to_card_invoice(selected_id) if selected_id is not None else None\n"
        '        if selected_invoice is not None and selected_invoice["user_id"] == tg_user["id"] and _p13_mini_blocked_card_status(tenant.db, selected_invoice):\n'
        '            raise HTTPException(status_code=403, detail="Composite Mini App retrieval is unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "get_verified_user",
        lambda s: once(
            once(s, "def get_verified_user(x_init_data", "def get_verified_user(request: Request, x_init_data"),
            '    tg_user = result["user"]',
            '    tg_user = result["user"]\n' + p33_checks + card_stat_g,
        ),
    )

    # Group E: remaining 5 Mini App routes
    ipn_g = (
        "        if _p13_mini_blocked_ipn(db, invoice):\n"
        '            raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "api_nowpayments_ipn",
        lambda s: once(s, "        await asyncio.to_thread(\n            db.merge_extra_invoice_meta", ipn_g + "        await asyncio.to_thread(\n            db.merge_extra_invoice_meta"),
    )
    noa_g = (
        "    if _p13_mini_blocked_noapay(db, invoice):\n"
        '        raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "api_noapay_webhook",
        lambda s: once(s, "    result = await noapay_payment.try_verify_and_finalize(db, invoice)", noa_g + "    result = await noapay_payment.try_verify_and_finalize(db, invoice)"),
    )
    sms_g = (
        "    candidate = db.get_pending_card_to_card_invoice_by_amount(amount_toman)\n"
        "    if candidate is not None and _p13_mini_blocked_sms(db, candidate):\n"
        '        raise HTTPException(status_code=403, detail="composite_unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "api_sms_forwarder_webhook",
        lambda s: once(s, "    invoice = card_to_card_payment.match_and_complete(", sms_g + "    invoice = card_to_card_payment.match_and_complete("),
    )
    cw_g = (
        "    if _p13_mini_blocked_custom_webhook(db, invoice):\n"
        '        raise HTTPException(403, "composite_unsupported")\n'
    )
    cw_log = (
        "    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n"
        '                          status=str(parsed.get("success")), raw_body=json.dumps(body, ensure_ascii=False))'
    )
    m_ref = change_fn(m_ref, "api_custom_gateway_webhook", lambda s: once(s, cw_log, cw_g + cw_log))
    cr_g = (
        "    if _p13_mini_blocked_custom_return(db, invoice):\n"
        '        raise HTTPException(403, "composite_unsupported")\n'
    )
    m_ref = change_fn(
        m_ref,
        "api_custom_gateway_return",
        lambda s: once(s, "    gw = payment_engine.GenericGateway(config)", cr_g + "    gw = payment_engine.GenericGateway(config)"),
    )

    # ---- 5. database.py (Group E 12 provider maintenance methods) ----
    d_helpers = (
        ORDER_HELPER_TEMPLATE.format(fn="_p13_db_order_blocked_base")
        + INVOICE_HELPER_TEMPLATE.format(fn="_p13_db_inv_blocked_base", order_fn="_p13_db_order_blocked_base")
    )
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        for op in ("expire", "purge", "cancel"):
            d_helpers += f"_p13_db_blocked_{p}_{op} = _p13_db_inv_blocked_base\n"
    d_ref = d_helpers + db_src
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        d_ref = change_fn(d_ref, f"expire_stale_{p}_invoices", lambda _, p=p: _db_expire_body(p))
        d_ref = change_fn(d_ref, f"purge_old_{p}_invoices", lambda _, p=p: _db_purge_body(p))
        d_ref = change_fn(d_ref, f"cancel_and_delete_{p}_invoice", lambda _, p=p: _db_cancel_body(p))

    return r_ref, w_ref, a_ref, u_ref, m_ref, d_ref


def variants(ren_src: str, web_src: str, admin_src: str, user_src: str, mini_src: str, db_src: str):
    EXPECT.clear()
    refs = list(_build_reference(ren_src, web_src, admin_src, user_src, mini_src, db_src))
    yield "reference", *refs

    def node(fn: str, param: str | None = None) -> str:
        return f"{TEST_FILE}::{fn}" if param is None else f"{TEST_FILE}::{fn}[{param}]"

    def emit(key: str, idx: int, new_text: str, targets: list[tuple[str, str]]):
        out = list(refs)
        out[idx] = new_text
        assert out != refs, key
        ast.parse(new_text)
        EXPECT[key] = targets
        return (key, *out)

    r_ref, w_ref, a_ref, u_ref, m_ref, d_ref = refs

    # =========================================================================
    # Group A: renewal_engine.py (6 mutants)
    # =========================================================================
    yield emit(
        "a_omit_custom_orig",
        0,
        once(r_ref, "_p13_engine_order_blocked(db, order)", "_p13_engine_order_blocked(db, order, check_custom_orig=False)"),
        [(node("test_p13_execute_renewal_originating_order", "custom-custom_orig_composite"), "must refuse composite originating order")],
    )
    yield emit(
        "a_omit_pool_orig",
        0,
        once(r_ref, "_p13_engine_order_blocked(db, order)", "_p13_engine_order_blocked(db, order, check_pool_orig=False)"),
        [(node("test_p13_execute_renewal_originating_order", "config-pool_orig_composite"), "must refuse composite originating order")],
    )
    yield emit(
        "a_late_after_provider",
        0,
        change_fn(
            r_ref,
            "execute_renewal",
            lambda s: once(
                once(s, '    if _p13_engine_order_blocked(db, order):\n        raise RenewalError("Unsupported composite legacy renewal")\n', ""),
                "            provider = get_provider(server)",
                '            provider = get_provider(server)\n            if _p13_engine_order_blocked(db, order):\n                raise RenewalError("Unsupported composite legacy renewal")',
            ),
        ),
        [(node("test_p13_execute_renewal_originating_order", "custom-custom_orig_composite"), "must refuse composite originating order")],
    )
    yield emit(
        "a_wrong_reason",
        0,
        once(r_ref, '"Unsupported composite legacy renewal"', '"Unavailable"'),
        [(node("test_p13_execute_renewal_originating_order", "custom-custom_orig_composite"), "must raise explicit composite RenewalError")],
    )
    yield emit(
        "a_strict_cross_owner",
        0,
        once(r_ref, "_p13_engine_order_blocked(db, order)", "_p13_engine_order_blocked(db, order, strict_cross_owner=True)"),
        [(node("test_p13_execute_renewal_originating_order", "custom-custom_orig_other_owner"), "wrongly refused")],
    )
    yield emit(
        "a_strict_null_orig",
        0,
        once(r_ref, "_p13_engine_order_blocked(db, order)", "_p13_engine_order_blocked(db, order, strict_null_orig=True)"),
        [(node("test_p13_execute_renewal_originating_order", "custom-custom_orig_null"), "wrongly refused")],
    )

    # =========================================================================
    # Group B: Mini App order webhooks (21 mutants)
    # =========================================================================
    for gw in ("abangateway", "blupal", "plisio"):
        bind = f"_p13_wh_blocked_{gw} = _p13_mini_inv_blocked_base"
        for label, kw, mode_name in (
            ("omit_purchase_prod", "check_new_prod=False", "custom_purchase_product"),
            ("omit_renewal_prod", "check_renewal_prod=False", "custom_renewal_product"),
            ("omit_custom_orig", "check_custom_orig=False", "custom_renewal_orig"),
            ("omit_pool_orig", "check_pool_orig=False", "pool_renewal_orig"),
        ):
            yield emit(
                f"b_{gw}_{label}",
                4,
                once(m_ref, bind, f"_p13_wh_blocked_{gw} = lambda db, inv: _p13_mini_inv_blocked_base(db, inv, {kw})"),
                [(node("test_p13_miniapp_webhooks_custom_product_and_origin", f"{gw}-{mode_name}"), f"p13 api_{gw}_webhook ({mode_name}) must refuse composite")],
            )
        # Late after first side effect
        if gw in ("abangateway", "blupal"):
            wh_g = f"    if _p13_wh_blocked_{gw}(db, invoice):\n        raise HTTPException(403, \"composite_unsupported\")\n"
            anchor = f"    result = await {gw}_payment.try_verify_and_finalize(db, invoice)\n"
            late_src = change_fn(m_ref, f"api_{gw}_webhook", lambda s, g=wh_g, a=anchor: once(once(s, g, ""), a, a + g))
        else:
            pl_g = '    _p13_plisio_inv = db.get_crypto_invoice_by_txn(txn_id)\n    if _p13_plisio_inv is not None and _p13_wh_blocked_plisio(db, _p13_plisio_inv):\n        raise HTTPException(403, "composite_unsupported")\n'
            pl_a = '    invoice = db.get_crypto_invoice_by_txn(txn_id)\n'
            late_src = change_fn(m_ref, "api_plisio_webhook", lambda s, g=pl_g, a=pl_a: once(once(s, g, ""), a, a + g))
        yield emit(
            f"b_{gw}_late_after_first",
            4,
            late_src,
            [(node("test_p13_miniapp_webhooks_custom_product_and_origin", f"{gw}-custom_renewal_orig"), f"p13 api_{gw}_webhook (custom_renewal_orig) must refuse before")],
        )
        yield emit(
            f"b_{gw}_wrong_reason",
            4,
            change_fn(m_ref, f"api_{gw}_webhook", lambda s: once(s, 'raise HTTPException(403, "composite_unsupported")', 'raise HTTPException(403, "unavailable")')),
            [(node("test_p13_miniapp_webhooks_custom_product_and_origin", f"{gw}-custom_renewal_orig"), f"p13 api_{gw}_webhook (custom_renewal_orig) must refuse composite")],
        )

    yield emit(
        "b_strict_cross_owner",
        4,
        once(m_ref, "_p13_wh_blocked_abangateway = _p13_mini_inv_blocked_base", "_p13_wh_blocked_abangateway = lambda db, inv: _p13_mini_inv_blocked_base(db, inv, strict_cross_owner=True)"),
        [(node("test_p13_miniapp_webhooks_custom_product_and_origin", "abangateway-pool_renewal_other_owner_orig"), "permitted pool_renewal_other_owner_orig must succeed")],
    )
    yield emit(
        "b_wrong_namespace_collision",
        4,
        once(m_ref, "_p13_wh_blocked_blupal = _p13_mini_inv_blocked_base", "_p13_wh_blocked_blupal = lambda db, inv: _p13_mini_inv_blocked_base(db, inv, wrong_new_ns=True)"),
        [(node("test_p13_miniapp_webhooks_custom_product_and_origin", "blupal-custom_purchase_legacy"), "permitted custom_purchase_legacy must succeed")],
    )
    pl_early = (
        '    _p13_early_inv = tenant.db.get_crypto_invoice_by_txn(body_txn_id) if body_txn_id else None\n'
        '    if _p13_early_inv is not None and _p13_wh_blocked_plisio(tenant.db, _p13_early_inv):\n'
        '        raise HTTPException(403, "composite_unsupported")\n'
    )
    yield emit(
        "b_plisio_before_hmac",
        4,
        change_fn(m_ref, "api_plisio_webhook", lambda s: once(s, "    if not plisio_client.verify_callback(", pl_early + "    if not plisio_client.verify_callback(")),
        [(node("test_p13_plisio_bad_signature_before_composite"), "must check HMAC signature (401) before composite refusal")],
    )

    # =========================================================================
    # Group C: Manual order review (15 mutants)
    # =========================================================================
    for caller, idx, bind_name, fn_name, late_anchor, guard_block in (
        (
            "web_approve",
            1,
            "_p13_web_approve_blocked = _p13_web_order_blocked_base",
            "api_approve_order",
            "    if not (await asyncio.to_thread(db.claim_order, order_id)):\n        raise HTTPException(400, \"سفارش یافت نشد یا قبلاً بررسی شده.\")\n",
            '    if await asyncio.to_thread(_p13_web_approve_blocked, db, order):\n        raise HTTPException(403, "Unsupported composite legacy review")\n',
        ),
        (
            "web_reject",
            1,
            "_p13_web_reject_blocked = _p13_web_order_blocked_base",
            "api_reject_order",
            "    if not (await asyncio.to_thread(db.reject_order, order_id)):\n        raise HTTPException(400, \"سفارش یافت نشد یا قبلاً بررسی شده.\")\n",
            '    if await asyncio.to_thread(_p13_web_reject_blocked, db, order):\n        raise HTTPException(403, "Unsupported composite legacy review")\n',
        ),
        (
            "tg_approve",
            2,
            "_p13_tg_approve_blocked = _p13_admin_order_blocked_base",
            "cb_order_approve",
            '        if not (await asyncio.to_thread(db.claim_order, order_id)):\n            await call.answer("این سفارش قبلاً بررسی شده است.", show_alert=True)\n            return\n',
            '        if await asyncio.to_thread(_p13_tg_approve_blocked, db, order):\n            await call.answer("Unsupported composite legacy review", show_alert=True)\n            return\n',
        ),
        (
            "tg_reject",
            2,
            "_p13_tg_reject_blocked = _p13_admin_order_blocked_base",
            "cb_order_reject",
            '        if not (await asyncio.to_thread(db.reject_order, order_id)):\n            await call.answer("این سفارش قبلاً بررسی شده است.", show_alert=True)\n            return\n',
            '        if await asyncio.to_thread(_p13_tg_reject_blocked, db, order):\n            await call.answer("Unsupported composite legacy review", show_alert=True)\n            return\n',
        ),
    ):
        base_fn = "_p13_web_order_blocked_base" if idx == 1 else "_p13_admin_order_blocked_base"
        lhs = bind_name.split(" = ")[0]
        src = refs[idx]
        yield emit(
            f"c_{caller}_omit_custom_orig",
            idx,
            once(src, bind_name, f"{lhs} = lambda db, order: {base_fn}(db, order, check_custom_orig=False)"),
            [(node("test_p13_manual_review_originating_order", f"{caller}-custom_orig_composite"), f"p13 {caller} (custom_orig_composite) must refuse composite originating order")],
        )
        yield emit(
            f"c_{caller}_omit_pool_orig",
            idx,
            once(src, bind_name, f"{lhs} = lambda db, order: {base_fn}(db, order, check_pool_orig=False)"),
            [(node("test_p13_manual_review_originating_order", f"{caller}-pool_orig_composite"), f"p13 {caller} (pool_orig_composite) must refuse composite originating order")],
        )
        yield emit(
            f"c_{caller}_late_after_claim_or_reject",
            idx,
            change_fn(src, fn_name, lambda s, g=guard_block, a=late_anchor: once(once(s, g, ""), a, a + g)),
            [(node("test_p13_manual_review_originating_order", f"{caller}-custom_orig_composite"), f"p13 {caller} (custom_orig_composite) must refuse composite originating order")],
        )

    yield emit(
        "c_web_wrong_reason",
        1,
        change_fn(w_ref, "api_approve_order", lambda s: once(s, '"Unsupported composite legacy review"', '"Unavailable"')),
        [(node("test_p13_manual_review_originating_order", "web_approve-custom_orig_composite"), "must return HTTP 403 with composite reason")],
    )
    yield emit(
        "c_tg_wrong_reason",
        2,
        change_fn(a_ref, "cb_order_approve", lambda s: once(s, '"Unsupported composite legacy review"', '"Unavailable"')),
        [(node("test_p13_manual_review_originating_order", "tg_approve-custom_orig_composite"), "must return explicit composite alert")],
    )
    yield emit(
        "c_strict_cross_owner",
        1,
        once(w_ref, "_p13_web_approve_blocked = _p13_web_order_blocked_base", "_p13_web_approve_blocked = lambda db, order: _p13_web_order_blocked_base(db, order, strict_cross_owner=True)"),
        [(node("test_p13_manual_review_originating_order", "web_approve-pool_orig_other_owner"), "permitted pool_orig_other_owner must succeed")],
    )

    # =========================================================================
    # Group D: P33 Mini App signed order invoice creation (13 mutants)
    # =========================================================================
    for b in P33_BINDINGS:
        yield emit(
            f"d_{b}_omit_orig",
            4,
            once(
                m_ref,
                f"_p13_p33_order_blocked_{b} = _p13_mini_order_blocked_base",
                f"_p13_p33_order_blocked_{b} = lambda db, order, uid=None: _p13_mini_order_blocked_base(db, order, uid, check_custom_orig=False)",
            ),
            [(node("test_p13_miniapp_order_invoice_originating_order", f"{b}-custom_orig_composite"), f"p13 P33 {b} (custom_orig_composite) must refuse composite originating order")],
        )
    yield emit(
        "d_omit_pool_orig",
        4,
        once(
            m_ref,
            "_p13_p33_order_blocked_crypto = _p13_mini_order_blocked_base",
            "_p13_p33_order_blocked_crypto = lambda db, order, uid=None: _p13_mini_order_blocked_base(db, order, uid, check_pool_orig=False)",
        ),
        [(node("test_p13_miniapp_order_invoice_originating_order", "crypto-pool_orig_composite"), "p13 P33 crypto (pool_orig_composite) must refuse composite originating order")],
    )
    p33_crypto_line = '    if _p13_op == \'api_order_crypto_invoice\':\n        _p13_p33_require(tenant.db, int(request.path_params["order_id"]), tg_user["id"], _p13_p33_order_blocked_crypto)\n'
    yield emit(
        "d_late_after_upsert",
        4,
        change_fn(
            m_ref,
            "get_verified_user",
            lambda s: once(once(s, p33_crypto_line, ""), '    return tg_user["id"], tenant.db, tenant', p33_crypto_line + '    return tg_user["id"], tenant.db, tenant'),
        ),
        [(node("test_p13_miniapp_order_invoice_originating_order", "crypto-custom_orig_composite"), "must refuse before add_or_update_user and gateway dispatch")],
    )
    yield emit(
        "d_wrong_reason",
        4,
        once(m_ref, 'reason="composite_unsupported"', 'reason="unavailable"'),
        [(node("test_p13_miniapp_order_invoice_originating_order", "crypto-custom_orig_composite"), "p13 P33 crypto (custom_orig_composite) must refuse composite originating order")],
    )
    yield emit(
        "d_strict_cross_owner",
        4,
        once(
            m_ref,
            "_p13_p33_order_blocked_crypto = _p13_mini_order_blocked_base",
            "_p13_p33_order_blocked_crypto = lambda db, order, uid=None: _p13_mini_order_blocked_base(db, order, uid, strict_cross_owner=True)",
        ),
        [(node("test_p13_miniapp_order_invoice_originating_order", "crypto-pool_orig_other_owner"), "permitted pool_orig_other_owner must succeed")],
    )
    yield emit(
        "d_foreign_disclosure",
        4,
        once(m_ref, "allow_foreign=False", "allow_foreign=True"),
        [(node("test_p13_miniapp_order_invoice_auth_boundaries", "foreign_order"), "foreign caller must not receive composite disclosure")],
    )
    p33_before_sig = (
        '    if getattr(request.scope.get("endpoint"), "__name__", "") == "api_order_crypto_invoice":\n'
        '        _p13_p33_require(tenant.db, int(request.path_params["order_id"]), 5101, _p13_p33_order_blocked_crypto, allow_foreign=True)\n'
    )
    yield emit(
        "d_before_signature",
        4,
        change_fn(m_ref, "get_verified_user", lambda s: once(s, "    result = validate_init_data(", p33_before_sig + "    result = validate_init_data(")),
        [(node("test_p13_miniapp_order_invoice_auth_boundaries", "bad_signature"), "invalid initData signature must fail 401 before composite check")],
    )

    # =========================================================================
    # Group E: All 37 _p34_blocked_invoice callers (37 per-caller + 8 shared = 45 mutants)
    # =========================================================================
    # E1: handlers_user.py (4)
    yield emit(
        "e_u_card_omit_orig",
        3,
        once(u_ref, "_p13_user_blocked_card = _p13_user_inv_blocked_base", "_p13_user_blocked_card = lambda db, inv: _p13_user_inv_blocked_base(db, inv, check_custom_orig=False)"),
        [(node("test_p13_user_card_auto_origin", "custom_orig_composite"), "p13 cb_check_card_auto must refuse")],
    )
    for p in ("abangateway", "blupal", "noapay"):
        yield emit(
            f"e_u_{p}_omit_orig",
            3,
            once(u_ref, f"_p13_user_blocked_{p} = _p13_user_inv_blocked_base", f"_p13_user_blocked_{p} = lambda db, inv: _p13_user_inv_blocked_base(db, inv, check_custom_orig=False)"),
            [(node("test_p13_user_provider_check_origin", f"{p}-custom_orig_composite"), f"p13 cb_check_{p} must refuse")],
        )

    # E2: handlers_admin.py check (3)
    for p in ("abangateway", "blupal", "noapay"):
        yield emit(
            f"e_a_check_{p}_omit_orig",
            2,
            once(a_ref, f"_p13_admin_blocked_check_{p} = _p13_admin_inv_blocked_base", f"_p13_admin_blocked_check_{p} = lambda db, inv: _p13_admin_inv_blocked_base(db, inv, check_custom_orig=False)"),
            [(node("test_p13_admin_provider_check_origin", f"{p}-custom_orig_composite"), f"p13 cb_check_{p}_invoice must refuse")],
        )

    # E3: miniapp/server.py 6 provider routes
    for key_name, route_name, err_sub in (
        ("ipn", "nowpayments_ipn", "p13 api_nowpayments_ipn must refuse"),
        ("noapay", "noapay_webhook", "p13 api_noapay_webhook must refuse"),
        ("sms", "sms_forwarder", "p13 api_sms_forwarder_webhook must refuse"),
        ("card_status", "card_auto_status", "p13 api_card_auto_invoice_status must refuse"),
        ("custom_webhook", "custom_webhook", "p13 api_custom_gateway_webhook must refuse"),
        ("custom_return", "custom_return", "p13 api_custom_gateway_return must refuse"),
    ):
        yield emit(
            f"e_m_{key_name}_omit_orig",
            4,
            once(m_ref, f"_p13_mini_blocked_{key_name} = _p13_mini_inv_blocked_base", f"_p13_mini_blocked_{key_name} = lambda db, inv: _p13_mini_inv_blocked_base(db, inv, check_custom_orig=False)"),
            [(node("test_p13_miniapp_provider_routes_origin", f"{route_name}-custom_orig_composite"), err_sub)],
        )

    # E4: database.py 12 maintenance methods
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        for op, reason in (
            ("expire", f"p13 expire_stale_{p}_invoices must protect"),
            ("purge", f"p13 purge_old_{p}_invoices must protect"),
            ("cancel", "DID NOT RAISE"),
        ):
            yield emit(
                f"e_d_{p}_{op}_omit_orig",
                5,
                once(d_ref, f"_p13_db_blocked_{p}_{op} = _p13_db_inv_blocked_base", f"_p13_db_blocked_{p}_{op} = lambda db, inv: _p13_db_inv_blocked_base(db, inv, check_custom_orig=False)"),
                [(node("test_p13_provider_db_maintenance_origin", f"{p}-{op}-custom_orig_composite"), reason)],
            )

    # E5: handlers_admin.py 12 list/view/cancel callbacks
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        for op, reason in (
            ("list", f"p13 cb_admin_{p}_payments must exclude"),
            ("view", f"p13 cb_view_{p}_invoice must refuse"),
            ("cancel", f"p13 cb_cancel_{p}_invoice must refuse"),
        ):
            yield emit(
                f"e_a_{p}_{op}_omit_orig",
                2,
                once(a_ref, f"_p13_admin_blocked_{p}_{op} = _p13_admin_inv_blocked_base", f"_p13_admin_blocked_{p}_{op} = lambda db, inv: _p13_admin_inv_blocked_base(db, inv, check_custom_orig=False)"),
                [(node("test_p13_admin_provider_list_view_cancel_origin", f"{p}-{op}-custom_orig_composite"), reason)],
            )

    # 8 shared Group E rule/ordering/strictness mutants
    yield emit(
        "e_user_omit_pool_orig",
        3,
        once(u_ref, "_p13_user_blocked_abangateway = _p13_user_inv_blocked_base", "_p13_user_blocked_abangateway = lambda db, inv: _p13_user_inv_blocked_base(db, inv, check_pool_orig=False)"),
        [(node("test_p13_user_provider_check_origin", "abangateway-pool_orig_composite"), "p13 cb_check_abangateway must refuse")],
    )
    yield emit(
        "e_user_strict_cross_owner",
        3,
        once(u_ref, "_p13_user_blocked_abangateway = _p13_user_inv_blocked_base", "_p13_user_blocked_abangateway = lambda db, inv: _p13_user_inv_blocked_base(db, inv, strict_cross_owner=True)"),
        [(node("test_p13_user_provider_check_origin", "abangateway-pool_orig_other_owner"), "must emit progress ack")],
    )
    u_card_g = (
        "        if await asyncio.to_thread(_p13_user_blocked_card, db, invoice):\n"
        '            await call.answer("composite_unsupported", show_alert=True)\n'
        "            return\n"
    )
    yield emit(
        "e_user_card_late_expire",
        3,
        change_fn(u_ref, "cb_check_card_auto", lambda s: once(once(s, u_card_g, ""), "        await asyncio.to_thread(db.expire_stale_card_to_card_invoices)\n", "        await asyncio.to_thread(db.expire_stale_card_to_card_invoices)\n" + u_card_g)),
        [(node("test_p13_user_card_auto_origin", "custom_orig_composite"), "p13 cb_check_card_auto must refuse")],
    )
    a_check_g = (
        "        if await asyncio.to_thread(_p13_admin_blocked_check_noapay, db, invoice):\n"
        '            await call.answer("composite_unsupported", show_alert=True)\n'
        "            return\n"
    )
    yield emit(
        "e_admin_check_late_ack",
        2,
        change_fn(a_ref, "cb_check_noapay_invoice", lambda s: once(once(s, a_check_g, ""), '        await call.answer("در حال بررسی...")\n', '        await call.answer("در حال بررسی...")\n' + a_check_g)),
        [(node("test_p13_admin_provider_check_origin", "noapay-custom_orig_composite"), "p13 cb_check_noapay_invoice must refuse")],
    )
    card_stat_block = (
        '    if _p13_op == "api_card_auto_invoice_status":\n'
        "        try:\n"
        '            selected_id = int(request.path_params.get("invoice_id"))\n'
        "        except (TypeError, ValueError):\n"
        "            selected_id = None\n"
        "        selected_invoice = tenant.db.get_card_to_card_invoice(selected_id) if selected_id is not None else None\n"
        '        if selected_invoice is not None and selected_invoice["user_id"] == tg_user["id"] and _p13_mini_blocked_card_status(tenant.db, selected_invoice):\n'
        '            raise HTTPException(status_code=403, detail="Composite Mini App retrieval is unsupported")\n'
    )
    yield emit(
        "e_mini_card_late_upsert",
        4,
        change_fn(m_ref, "get_verified_user", lambda s: once(once(s, card_stat_block, ""), '    return tg_user["id"], tenant.db, tenant', card_stat_block + '    return tg_user["id"], tenant.db, tenant')),
        [(node("test_p13_miniapp_provider_routes_origin", "card_auto_status-custom_orig_composite"), "p13 api_card_auto_invoice_status must refuse")],
    )
    cw_g = '    if _p13_mini_blocked_custom_webhook(db, invoice):\n        raise HTTPException(403, "composite_unsupported")\n'
    cw_log = '    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n                          status=str(parsed.get("success")), raw_body=json.dumps(body, ensure_ascii=False))\n'
    yield emit(
        "e_mini_custom_webhook_late_log",
        4,
        change_fn(m_ref, "api_custom_gateway_webhook", lambda s: once(once(s, cw_g, ""), cw_log, cw_log + cw_g)),
        [(node("test_p13_miniapp_provider_routes_origin", "custom_webhook-custom_orig_composite"), "p13 api_custom_gateway_webhook must refuse")],
    )
    yield emit(
        "e_db_cancel_late_delete",
        5,
        change_fn(
            d_ref,
            "cancel_and_delete_crypto_invoice",
            lambda s: once(
                s,
                '        if invoice is not None and _p13_db_blocked_crypto_cancel(self, invoice):\n            raise ValueError("composite_unsupported")\n        with self._get_conn() as conn:\n            conn.execute("DELETE FROM crypto_invoices WHERE id=?", (invoice_id,))\n',
                '        with self._get_conn() as conn:\n            conn.execute("DELETE FROM crypto_invoices WHERE id=?", (invoice_id,))\n        if invoice is not None and _p13_db_blocked_crypto_cancel(self, invoice):\n            raise ValueError("composite_unsupported")\n',
            ),
        ),
        [(node("test_p13_provider_db_maintenance_origin", "crypto-cancel-custom_orig_composite"), "p13 cancel_and_delete_crypto_invoice must refuse")],
    )
    yield emit(
        "e_admin_list_omit_diagnostic",
        2,
        change_fn(a_ref, "cb_admin_crypto_payments", lambda s: once(s, '            logging.getLogger(__name__).warning("composite_unsupported")\n', "            pass\n")),
        [(node("test_p13_admin_provider_list_view_cancel_origin", "crypto-list-custom_orig_composite"), "p13 cb_admin_crypto_payments must emit composite exclusion diagnostic")],
    )
