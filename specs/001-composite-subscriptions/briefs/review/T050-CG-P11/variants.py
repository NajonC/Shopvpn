"""T050-CG-P11 scratch-only reference & independent per-caller rule-based mutants.

Covers all 19 extra-gateway callers across:
- database.py (5485, 5497, 5505, 5516, 5520)
- extra_gateway_payment.py (141, 243, 332, 359, 371, 392)
- extra_gateway_user.py (69, 87, 101)
- extra_gateway_admin.py (89, 94, 236, 274, 296)
"""
from __future__ import annotations

import ast
import json

SOURCES = [
    "database.py",
    "extra_gateway_payment.py",
    "extra_gateway_user.py",
    "extra_gateway_admin.py",
]
EXPECT: dict[str, list[tuple[str, str]]] = {}

TEST_FILE = "tests/integration/test_composite_extra_gateway_premigration_and_multiitem.py"

HELPER_TEMPLATE = '''
def {fn}(conn_or_db, kind, ref_id):
    if kind != "reseller_request":
        return False
    import json as _p11_json
    def _eval(conn):
        prod_cols = {{r["name"] for r in conn.execute("PRAGMA table_info(products)").fetchall()}}
        req_cols = {{r["name"] for r in conn.execute("PRAGMA table_info(reseller_requests)").fetchall()}}
        has_prod_kind = "service_kind" in prod_cols
        has_req_kind = "service_kind" in req_cols
        if not has_prod_kind and not has_req_kind:
            return False
        req = conn.execute(
            "SELECT * FROM reseller_requests WHERE id=? AND supply_model='fixed_product'",
            (int(ref_id),),
        ).fetchone()
        if req is None:
            return False
        if has_req_kind and req["service_kind"] == "composite":
            return True
        if not has_prod_kind:
            return False
        ids = [int(req["supply_product_id"])] if req["supply_product_id"] else []
        text = req["request_text"] or ""
        marker = "[[RESSELLER_SUPPLY_ITEMS:"
        if marker in text:
            try:
                raw, _end = _p11_json.JSONDecoder().raw_decode(text.split(marker, 1)[1].lstrip())
                if isinstance(raw, list):
                    for item in raw:
                        if isinstance(item, dict) and item.get("product_id"):
                            pid = int(item["product_id"])
                            if pid > 0:
                                ids.append(pid)
            except Exception:
                pass
        if not ids:
            return False
        placeholders = ",".join("?" for _ in ids)
        row = conn.execute(
            f"SELECT 1 FROM products WHERE id IN ({{placeholders}}) AND service_kind='composite' LIMIT 1",
            tuple(ids),
        ).fetchone()
        return row is not None
    if hasattr(conn_or_db, "_get_conn"):
        with conn_or_db._get_conn() as _conn:
            return _eval(_conn)
    return _eval(conn_or_db)

'''

PREMIGRATION_CRASH_HELPER = '''
def {fn}(conn_or_db, kind, ref_id):
    if kind != "reseller_request":
        return False
    def _eval(conn):
        row = conn.execute(
            "SELECT p.service_kind FROM reseller_requests r JOIN products p ON p.id=r.supply_product_id "
            "WHERE r.id=? AND r.supply_model='fixed_product'",
            (int(ref_id),),
        ).fetchone()
        return row is not None and row["service_kind"] == "composite"
    if hasattr(conn_or_db, "_get_conn"):
        with conn_or_db._get_conn() as _conn:
            return _eval(_conn)
    return _eval(conn_or_db)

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
    out = "".join(lines[: node.lineno - 1]) + fn("".join(lines[node.lineno - 1 : node.end_lineno])) + "".join(
        lines[node.end_lineno :]
    )
    ast.parse(out)
    return out


def make_variant_helper(fn_name: str, kind: str) -> str:
    if kind == "premigration_crash":
        return PREMIGRATION_CRASH_HELPER.format(fn=fn_name)
    base = HELPER_TEMPLATE.format(fn=fn_name)
    if kind == "primary_only":
        return once(base, 'if marker in text:', 'if False and marker in text:')
    if kind == "omit_request_kind":
        return once(base, 'if has_req_kind and req["service_kind"] == "composite":', 'if False:')
    if kind == "broken_decoder":
        old = 'raw, _end = _p11_json.JSONDecoder().raw_decode(text.split(marker, 1)[1].lstrip())'
        new = 'start = text.index(marker) + len(marker); end = text.index("]]", start); raw = _p11_json.loads(text[start:end])'
        return once(base, old, new)
    if kind == "strict_multiitem":
        return once(
            base,
            'if marker in text:',
            'if marker in text:\n            return True\n        if False and marker in text:',
        )
    if kind == "kind_collision":
        return once(base, 'if kind != "reseller_request":\n        return False', 'if False:\n        return False')
    if kind == "nonfixed_strict":
        return once(base, "AND supply_model='fixed_product'", "")
    raise ValueError(kind)


# ---- Database.py reference bodies ----

DB_BLOCKED_HELPER = '''
def _p11_db_blocked_ids(conn, predicate_fn):
    rows = conn.execute("SELECT id, kind, ref_id FROM extra_gateway_invoices").fetchall()
    return [r["id"] for r in rows if predicate_fn(conn, r["kind"], r["ref_id"])]

'''

DB_LIST_EXTRA = '''    def list_extra_invoices(self, limit: int = 50, gateway: str = None):
        limit = max(1, min(int(limit or 50), 200))
        with self._get_conn() as conn:
            if gateway:
                blocked = _p11_db_blocked_ids(conn, _p11_db_blocked_list_gateway)
                slots = ",".join("?" for _ in blocked) or "0"
                return conn.execute(
                    "SELECT * FROM extra_gateway_invoices WHERE gateway=? AND id NOT IN (" + slots + ") ORDER BY id DESC LIMIT ?",
                    (gateway, *blocked, limit),
                ).fetchall()
            blocked = _p11_db_blocked_ids(conn, _p11_db_blocked_list_all)
            slots = ",".join("?" for _ in blocked) or "0"
            return conn.execute(
                "SELECT * FROM extra_gateway_invoices WHERE id NOT IN (" + slots + ") ORDER BY id DESC LIMIT ?",
                (*blocked, limit),
            ).fetchall()
'''

DB_LIST_OPEN = '''    def list_open_extra_invoices(self, limit: int = 100):
        with self._get_conn() as conn:
            blocked = _p11_db_blocked_ids(conn, _p11_db_blocked_open)
            slots = ",".join("?" for _ in blocked) or "0"
            return conn.execute(
                "SELECT * FROM extra_gateway_invoices WHERE status IN ('new','pending') "
                "AND gateway != 'tgstars' AND id NOT IN (" + slots + ") ORDER BY id LIMIT ?",
                (*blocked, int(limit)),
            ).fetchall()
'''

DB_EXPIRE = '''    def expire_stale_extra_invoices(self):
        now = datetime.utcnow()
        with self._get_conn() as conn:
            blocked = _p11_db_blocked_ids(conn, _p11_db_blocked_expire)
            slots = ",".join("?" for _ in blocked) or "0"
            for key, meta in extra_gateway_registry.GATEWAYS.items():
                cutoff = (now - timedelta(minutes=int(meta["ttl_minutes"]))).strftime("%Y-%m-%d %H:%M:%S")
                conn.execute(
                    "UPDATE extra_gateway_invoices SET status='expired', updated_at=? "
                    "WHERE gateway=? AND status IN ('new','pending') AND created_at < ? AND id NOT IN (" + slots + ")",
                    (now.isoformat(), key, cutoff, *blocked),
                )
'''

DB_CANCEL = '''    def cancel_and_delete_extra_invoice(self, id_: int):
        with self._get_conn() as conn:
            inv = conn.execute("SELECT id, kind, ref_id FROM extra_gateway_invoices WHERE id=?", (id_,)).fetchone()
            if inv is not None and _p11_db_blocked_cancel(conn, inv["kind"], inv["ref_id"]):
                raise ValueError("Unsupported composite fixed-request cancellation")
            conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))
'''

DB_PURGE = '''    def purge_old_extra_invoices(self, days: int = 7):
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        with self._get_conn() as conn:
            blocked = _p11_db_blocked_ids(conn, _p11_db_blocked_purge)
            slots = ",".join("?" for _ in blocked) or "0"
            conn.execute(
                "DELETE FROM extra_gateway_invoices WHERE status IN ('completed','expired','cancelled') "
                "AND COALESCE(updated_at, created_at) < ? AND id NOT IN (" + slots + ")",
                (cutoff, *blocked),
            )
'''

# ---- extra_gateway_payment.py gates ----

EGP_CREATE_GATE = '''    if await asyncio.to_thread(_p11_egp_blocked_create, db, kind, ref_id):
        raise ExtraGatewayError("Unsupported composite fixed-request invoice")
'''
EGP_PAYABLE_GATE = '''    if await asyncio.to_thread(_p11_egp_blocked_payable, db, kind, ref_id):
        return False
'''
EGP_CHECK_GATE = '''    if await asyncio.to_thread(_p11_egp_blocked_check, db, invoice["kind"], invoice["ref_id"]):
        return "error:Unsupported composite fixed-request check"
'''
EGP_PROCESS_GATE = '''    if await asyncio.to_thread(_p11_egp_blocked_process, db, invoice["kind"], invoice["ref_id"]):
        return "error:Unsupported composite fixed-request processing", ""
'''
EGP_STARS_GATE = '''    if await asyncio.to_thread(_p11_egp_blocked_stars, db, invoice["kind"], invoice["ref_id"]):
        return "Unsupported composite fixed-request Stars payment"
'''
EGP_POLL_GATE = '''                if await asyncio.to_thread(_p11_egp_blocked_poll, db, invoice["kind"], invoice["ref_id"]):
                    await bot.send_message(invoice["user_id"], "Unsupported composite fixed-request polling")
                    continue
'''

# ---- extra_gateway_user.py gates ----

USER_PRE_GATE = '''        if invoice and await asyncio.to_thread(_p11_user_blocked_pre, db, invoice["kind"], invoice["ref_id"]):
            await query.answer(ok=False, error_message="Unsupported composite fixed-request Stars precheckout")
            return
'''
USER_SUCCESS_GATE = '''        invoice = await asyncio.to_thread(db.get_extra_invoice, invoice_id)
        if invoice and await asyncio.to_thread(_p11_user_blocked_success, db, invoice["kind"], invoice["ref_id"]):
            await message.answer("Unsupported composite fixed-request Stars payment")
            return
'''
USER_CB_GATE = '''        if invoice and await asyncio.to_thread(_p11_user_blocked_callback, db, invoice["kind"], invoice["ref_id"]):
            await call.answer("Unsupported composite fixed-request invoice status", show_alert=True)
            return
'''

# ---- extra_gateway_admin.py gates ----

ADMIN_ALL = '''
def _p11_admin_all_invoices(db):
    with db._get_conn() as conn:
        return conn.execute("SELECT * FROM extra_gateway_invoices ORDER BY id DESC").fetchall()

'''
ADMIN_SHOW = '''        blocked_ids = set()
        for invoice in await asyncio.to_thread(_p11_admin_all_invoices, db):
            if await asyncio.to_thread(_p11_admin_blocked_show, db, invoice["kind"], invoice["ref_id"]):
                blocked_ids.add(invoice["id"])
        if blocked_ids:
            await call.answer("Unsupported composite fixed-request admin list", show_alert=True)
            invoices = await asyncio.to_thread(db.list_extra_invoices, 50, key)
            invoices = [row for row in invoices if row["id"] not in blocked_ids]
        else:
            invoices = await _load_invoices(key)
'''
ADMIN_VIEW_GATE = '''        if await asyncio.to_thread(_p11_admin_blocked_view, db, invoice["kind"], invoice["ref_id"]):
            await call.answer("Unsupported composite fixed-request admin decision", show_alert=True)
            return
'''
ADMIN_CANCEL_GATE = '''        if await asyncio.to_thread(_p11_admin_blocked_cancel, db, invoice["kind"], invoice["ref_id"]):
            await call.answer("Unsupported composite fixed-request admin decision", show_alert=True)
            return
'''
ADMIN_CHECK_GATE = '''        if await asyncio.to_thread(_p11_admin_blocked_check, db, invoice["kind"], invoice["ref_id"]):
            await call.answer("Unsupported composite fixed-request admin decision", show_alert=True)
            return
'''


def _build_reference(db_src: str, egp_src: str, user_src: str, admin_src: str):
    # database.py
    db_helpers = HELPER_TEMPLATE.format(fn="_p11_db_blocked_base") + DB_BLOCKED_HELPER
    for entry in ("list_all", "list_gateway", "open", "expire", "purge", "cancel"):
        db_helpers += f"_p11_db_blocked_{entry} = _p11_db_blocked_base\n"
    db_ref = db_helpers + db_src
    db_ref = change_fn(db_ref, "list_extra_invoices", lambda _: DB_LIST_EXTRA)
    db_ref = change_fn(db_ref, "list_open_extra_invoices", lambda _: DB_LIST_OPEN)
    db_ref = change_fn(db_ref, "expire_stale_extra_invoices", lambda _: DB_EXPIRE)
    db_ref = change_fn(db_ref, "cancel_and_delete_extra_invoice", lambda _: DB_CANCEL)
    db_ref = change_fn(db_ref, "purge_old_extra_invoices", lambda _: DB_PURGE)

    # extra_gateway_payment.py
    egp_helpers = HELPER_TEMPLATE.format(fn="_p11_egp_blocked_base")
    for entry in ("create", "payable", "check", "process", "stars", "poll"):
        egp_helpers += f"_p11_egp_blocked_{entry} = _p11_egp_blocked_base\n"
    egp_ref = egp_helpers + egp_src
    egp_ref = change_fn(
        egp_ref,
        "create_invoice_for",
        lambda s: once(
            s,
            "    existing = await asyncio.to_thread(db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id)",
            EGP_CREATE_GATE
            + "    existing = await asyncio.to_thread(db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id)",
        ),
    )
    egp_ref = change_fn(
        egp_ref,
        "ref_still_payable",
        lambda s: once(s, '    ref_id = int(invoice["ref_id"])', '    ref_id = int(invoice["ref_id"])\n' + EGP_PAYABLE_GATE.rstrip()),
    )
    egp_ref = change_fn(
        egp_ref,
        "check_invoice",
        lambda s: once(s, '    if invoice["status"] == "completed":', EGP_CHECK_GATE + '    if invoice["status"] == "completed":'),
    )
    egp_ref = change_fn(
        egp_ref,
        "process_invoice",
        lambda s: once(s, "    result = await check_invoice(db, invoice)", EGP_PROCESS_GATE + "    result = await check_invoice(db, invoice)"),
    )
    egp_ref = change_fn(
        egp_ref,
        "process_stars_payment",
        lambda s: once(
            s,
            '    await asyncio.to_thread(db.merge_extra_invoice_meta, invoice_id, {"charge_id": charge_id})',
            EGP_STARS_GATE + '    await asyncio.to_thread(db.merge_extra_invoice_meta, invoice_id, {"charge_id": charge_id})',
        ),
    )
    egp_ref = change_fn(
        egp_ref,
        "poll_loop",
        lambda s: once(s, '                seen = last_checked.get(invoice["id"], 0)', EGP_POLL_GATE + '                seen = last_checked.get(invoice["id"], 0)'),
    )

    # extra_gateway_user.py
    user_helpers = HELPER_TEMPLATE.format(fn="_p11_user_blocked_base")
    for entry in ("pre", "success", "callback"):
        user_helpers += f"_p11_user_blocked_{entry} = _p11_user_blocked_base\n"
    user_ref = user_helpers + user_src
    user_ref = change_fn(user_ref, "stars_pre_checkout", lambda s: once(s, "        ok = bool(", USER_PRE_GATE + "        ok = bool("))
    user_ref = change_fn(
        user_ref,
        "stars_successful_payment",
        lambda s: once(s, "        notifier = egp._order_notifiers.get(id(db))", USER_SUCCESS_GATE + "        notifier = egp._order_notifiers.get(id(db))"),
    )
    user_ref = change_fn(
        user_ref,
        "cb_check_extra_gateway",
        lambda s: once(s, '        await call.answer("در حال بررسی وضعیت پرداخت...")', USER_CB_GATE + '        await call.answer("در حال بررسی وضعیت پرداخت...")'),
    )

    # extra_gateway_admin.py
    admin_helpers = HELPER_TEMPLATE.format(fn="_p11_admin_blocked_base") + ADMIN_ALL
    for entry in ("show", "view", "cancel", "check"):
        admin_helpers += f"_p11_admin_blocked_{entry} = _p11_admin_blocked_base\n"
    admin_ref = admin_helpers + admin_src
    admin_ref = change_fn(admin_ref, "_show_invoices", lambda s: once(s, "        invoices = await _load_invoices(key)\n", ADMIN_SHOW))
    admin_ref = change_fn(
        admin_ref,
        "cb_view_xgw_invoice",
        lambda s: once(s, '        meta = registry.GATEWAYS.get(invoice["gateway"]', ADMIN_VIEW_GATE + '        meta = registry.GATEWAYS.get(invoice["gateway"]'),
    )
    admin_ref = change_fn(
        admin_ref,
        "cb_cancel_xgw_invoice",
        lambda s: once(
            s,
            "        await asyncio.to_thread(db.cancel_and_delete_extra_invoice, invoice_id)",
            ADMIN_CANCEL_GATE + "        await asyncio.to_thread(db.cancel_and_delete_extra_invoice, invoice_id)",
        ),
    )
    admin_ref = change_fn(
        admin_ref,
        "cb_check_xgw_invoice",
        lambda s: once(s, '        await call.answer("در حال بررسی...")', ADMIN_CHECK_GATE + '        await call.answer("در حال بررسی...")'),
    )
    return db_ref, egp_ref, user_ref, admin_ref


def variants(db_src: str, egp_src: str, user_src: str, admin_src: str):
    EXPECT.clear()
    db_ref, egp_ref, user_ref, admin_ref = _build_reference(db_src, egp_src, user_src, admin_src)
    yield "reference", db_ref, egp_ref, user_ref, admin_ref

    def node(fn: str, param: str) -> str:
        return f"{TEST_FILE}::{fn}[{param}]"

    # ---- 1. database.py mutants (25) ----
    sql_fn = "test_p11_extra_sql_premigration_and_multiitem"
    for entry in ("list_all", "list_gateway", "open", "expire", "purge", "cancel"):
        for mkind, mode, reason in [
            ("premigration_crash", "premigration", "pre-migration schema compatibility failed"),
            ("primary_only", "secondary_composite", "p11 extra SQL"),
            ("omit_request_kind", "request_only_composite", "p11 extra SQL"),
        ]:
            key = f"sql_{entry}_{mkind}"
            mut = make_variant_helper(f"_p11_mut_{key}", mkind)
            patched = mut + once(
                db_ref,
                f"_p11_db_blocked_{entry} = _p11_db_blocked_base",
                f"_p11_db_blocked_{entry} = _p11_mut_{key}",
            )
            EXPECT[key] = [(node(sql_fn, f"{entry}-{mode}"), reason)]
            yield key, patched, egp_ref, user_ref, admin_ref

    for mkind, entry, mode, reason in [
        ("broken_decoder", "list_all", "secondary_composite", "p11 extra SQL exclusion"),
        ("strict_multiitem", "list_all", "multi_legacy", "p11 extra SQL"),
        ("kind_collision", "list_all", "wallet_collision", "p11 extra SQL"),
        ("nonfixed_strict", "list_all", "nonfixed_secondary", "p11 extra SQL"),
    ]:
        key = f"sql_{mkind}"
        mut = make_variant_helper(f"_p11_mut_{key}", mkind)
        patched = mut + once(
            db_ref,
            f"_p11_db_blocked_{entry} = _p11_db_blocked_base",
            f"_p11_db_blocked_{entry} = _p11_mut_{key}",
        )
        EXPECT[key] = [(node(sql_fn, f"{entry}-{mode}"), reason)]
        yield key, patched, egp_ref, user_ref, admin_ref

    # SQL ordering & reason mutants
    key = "sql_list_all_late_limit"
    patched = change_fn(
        db_ref,
        "list_extra_invoices",
        lambda s: once(
            s,
            '"SELECT * FROM extra_gateway_invoices WHERE id NOT IN (" + slots + ") ORDER BY id DESC LIMIT ?"',
            '"SELECT * FROM (SELECT * FROM extra_gateway_invoices ORDER BY id DESC LIMIT ?) WHERE id NOT IN (" + slots + ")"',
        ).replace("(*blocked, limit)", "(limit, *blocked)"),
    )
    EXPECT[key] = [(node(sql_fn, "list_all-secondary_composite"), "p11 extra SQL exclusion before limit")]
    yield key, patched, egp_ref, user_ref, admin_ref

    key = "sql_cancel_late_delete"
    patched = change_fn(
        db_ref,
        "cancel_and_delete_extra_invoice",
        lambda s: once(
            s,
            '            if inv is not None and _p11_db_blocked_cancel(conn, inv["kind"], inv["ref_id"]):\n'
            '                raise ValueError("Unsupported composite fixed-request cancellation")\n'
            '            conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))',
            '            conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))\n'
            '            conn.commit()\n'
            '            if inv is not None and _p11_db_blocked_cancel(conn, inv["kind"], inv["ref_id"]):\n'
            '                raise ValueError("Unsupported composite fixed-request cancellation")',
        ),
    )
    EXPECT[key] = [(node(sql_fn, "cancel-secondary_composite"), "p11 extra SQL cancellation refuses")]
    yield key, patched, egp_ref, user_ref, admin_ref

    key = "sql_cancel_reason"
    patched = change_fn(
        db_ref,
        "cancel_and_delete_extra_invoice",
        lambda s: once(s, "Unsupported composite fixed-request cancellation", "Unavailable"),
    )
    EXPECT[key] = [(node(sql_fn, "cancel-secondary_composite"), "p11 extra SQL explicit composite cancellation refusal")]
    yield key, patched, egp_ref, user_ref, admin_ref

    # ---- 2. extra_gateway_payment.py mutants (27) ----
    egp_targets = {
        "create": ("test_p11_extra_payable_premigration_and_multiitem", "create_new", "p11 create_invoice_for"),
        "payable": ("test_p11_extra_payable_premigration_and_multiitem", "payable", "p11 ref_still_payable"),
        "check": ("test_p11_extra_settlement_premigration_and_multiitem", "check_paid", "p11 settlement"),
        "process": ("test_p11_extra_settlement_premigration_and_multiitem", "process", "p11 settlement"),
        "stars": ("test_p11_extra_settlement_premigration_and_multiitem", "stars", "p11 settlement"),
        "poll": ("test_p11_extra_poll_loop_premigration_and_multiitem", None, "p11 poll_loop"),
    }
    for entry, (tfn, prefix, neg_reason) in egp_targets.items():
        for mkind, mode, reason in [
            ("premigration_crash", "premigration", "pre-migration schema compatibility failed"),
            ("primary_only", "secondary_composite", neg_reason),
            ("omit_request_kind", "request_only_composite", neg_reason),
        ]:
            key = f"egp_{entry}_{mkind}"
            mut = make_variant_helper(f"_p11_mut_{key}", mkind)
            patched = mut + once(
                egp_ref,
                f"_p11_egp_blocked_{entry} = _p11_egp_blocked_base",
                f"_p11_egp_blocked_{entry} = _p11_mut_{key}",
            )
            param = f"{prefix}-{mode}" if prefix else mode
            EXPECT[key] = [(node(tfn, param), reason)]
            yield key, db_ref, patched, user_ref, admin_ref

    for mkind, mode, reason in [
        ("broken_decoder", "secondary_composite", "p11 create_invoice_for"),
        ("strict_multiitem", "multi_legacy", "p11 create_invoice_for allowed"),
        ("kind_collision", "wallet_collision", "p11 create_invoice_for allowed"),
        ("nonfixed_strict", "nonfixed_secondary", "p11 create_invoice_for allowed"),
    ]:
        key = f"egp_{mkind}"
        mut = make_variant_helper(f"_p11_mut_{key}", mkind)
        patched = mut + once(
            egp_ref,
            "_p11_egp_blocked_create = _p11_egp_blocked_base",
            f"_p11_egp_blocked_create = _p11_mut_{key}",
        )
        EXPECT[key] = [(node("test_p11_extra_payable_premigration_and_multiitem", f"create_new-{mode}"), reason)]
        yield key, db_ref, patched, user_ref, admin_ref

    # Payment ordering mutants
    key = "egp_create_late_lookup"
    anchor = "    existing = await asyncio.to_thread(db.get_pending_extra_invoice_for_ref, gateway, kind, ref_id)"
    patched = change_fn(egp_ref, "create_invoice_for", lambda s: once(once(s, EGP_CREATE_GATE, ""), anchor, anchor + "\n" + EGP_CREATE_GATE.rstrip()))
    EXPECT[key] = [(node("test_p11_extra_payable_premigration_and_multiitem", "create_reuse-secondary_composite"), "p11 create_invoice_for crossed")]
    yield key, db_ref, patched, user_ref, admin_ref

    key = "egp_check_late_remote"
    patched = change_fn(
        egp_ref,
        "check_invoice",
        lambda s: once(
            once(s, EGP_CHECK_GATE, ""),
            "        state = await _remote_state(db, invoice)",
            "        state = await _remote_state(db, invoice)\n"
            + "".join("    " + line + "\n" for line in EGP_CHECK_GATE.splitlines()).rstrip(),
        ),
    )
    EXPECT[key] = [(node("test_p11_extra_settlement_premigration_and_multiitem", "check_paid-secondary_composite"), "p11 settlement crossed")]
    yield key, db_ref, patched, user_ref, admin_ref

    key = "egp_process_late_check"
    patched = change_fn(
        egp_ref,
        "process_invoice",
        lambda s: once(
            once(s, EGP_PROCESS_GATE, ""),
            "    result = await check_invoice(db, invoice)",
            "    result = await check_invoice(db, invoice)\n" + EGP_PROCESS_GATE.rstrip(),
        ),
    )
    EXPECT[key] = [(node("test_p11_extra_settlement_premigration_and_multiitem", "process-secondary_composite"), "p11 settlement crossed")]
    yield key, db_ref, patched, user_ref, admin_ref

    key = "egp_stars_late_merge"
    merge_line = '    await asyncio.to_thread(db.merge_extra_invoice_meta, invoice_id, {"charge_id": charge_id})'
    patched = change_fn(
        egp_ref,
        "process_stars_payment",
        lambda s: once(once(s, EGP_STARS_GATE, ""), merge_line, merge_line + "\n" + EGP_STARS_GATE.rstrip()),
    )
    EXPECT[key] = [(node("test_p11_extra_settlement_premigration_and_multiitem", "stars-secondary_composite"), "p11 settlement crossed")]
    yield key, db_ref, patched, user_ref, admin_ref

    key = "egp_poll_late_cache"
    cache_line = '                last_checked[invoice["id"]] = now'
    patched = change_fn(
        egp_ref,
        "poll_loop",
        lambda s: once(once(s, EGP_POLL_GATE, ""), cache_line, cache_line + "\n" + EGP_POLL_GATE.rstrip()),
    )
    EXPECT[key] = [(node("test_p11_extra_poll_loop_premigration_and_multiitem", "secondary_composite"), "p11 poll_loop explicit composite refusal")]
    yield key, db_ref, patched, user_ref, admin_ref

    # ---- 3. extra_gateway_user.py mutants (16) ----
    user_fn = "test_p11_extra_user_entries_premigration_and_multiitem"
    for entry in ("pre", "success", "callback"):
        for mkind, mode, reason in [
            ("premigration_crash", "premigration", "pre-migration schema compatibility failed"),
            ("primary_only", "secondary_composite", "p11 user entry"),
            ("omit_request_kind", "request_only_composite", "p11 user entry"),
        ]:
            key = f"user_{entry}_{mkind}"
            mut = make_variant_helper(f"_p11_mut_{key}", mkind)
            patched = mut + once(
                user_ref,
                f"_p11_user_blocked_{entry} = _p11_user_blocked_base",
                f"_p11_user_blocked_{entry} = _p11_mut_{key}",
            )
            EXPECT[key] = [(node(user_fn, f"{entry}-{mode}"), reason)]
            yield key, db_ref, egp_ref, patched, admin_ref

    for mkind, mode in [
        ("broken_decoder", "secondary_composite"),
        ("strict_multiitem", "multi_legacy"),
        ("kind_collision", "wallet_collision"),
        ("nonfixed_strict", "nonfixed_secondary"),
    ]:
        key = f"user_{mkind}"
        mut = make_variant_helper(f"_p11_mut_{key}", mkind)
        patched = mut + once(
            user_ref,
            "_p11_user_blocked_callback = _p11_user_blocked_base",
            f"_p11_user_blocked_callback = _p11_mut_{key}",
        )
        EXPECT[key] = [(node(user_fn, f"callback-{mode}"), "")]
        yield key, db_ref, egp_ref, patched, admin_ref

    key = "user_pre_late"
    patched = change_fn(user_ref, "stars_pre_checkout", lambda s: once(s, USER_PRE_GATE, "        await query.answer(ok=True)\n" + USER_PRE_GATE))
    EXPECT[key] = [(node(user_fn, "pre-secondary_composite"), "p11 user entry refusal must precede")]
    yield key, db_ref, egp_ref, patched, admin_ref

    key = "user_success_late"
    sc = (
        "        text = await egp.process_stars_payment(\n"
        "            db, bot, invoice_id, message.from_user.id, payment.total_amount, payment.currency,\n"
        "            payment.telegram_payment_charge_id, notifier,\n"
        "        )"
    )
    patched = change_fn(user_ref, "stars_successful_payment", lambda s: once(once(s, USER_SUCCESS_GATE, ""), sc, sc + "\n" + USER_SUCCESS_GATE.rstrip()))
    EXPECT[key] = [(node(user_fn, "success-secondary_composite"), "p11 user entry refusal must precede")]
    yield key, db_ref, egp_ref, patched, admin_ref

    key = "user_callback_late"
    cb_ack = '        await call.answer("در حال بررسی وضعیت پرداخت...")'
    patched = change_fn(user_ref, "cb_check_extra_gateway", lambda s: once(once(s, USER_CB_GATE, ""), cb_ack, cb_ack + "\n" + USER_CB_GATE.rstrip()))
    EXPECT[key] = [(node(user_fn, "callback-secondary_composite"), "p11 user entry refusal must precede")]
    yield key, db_ref, egp_ref, patched, admin_ref

    # ---- 4. extra_gateway_admin.py mutants (21) ----
    admin_fn = "test_p11_extra_admin_premigration_and_multiitem"
    admin_map = {
        "show": ("list", "p11 admin mixed listing"),
        "view": ("view", "p11 admin refusal"),
        "cancel": ("cancel", "p11 admin refusal"),
        "check": ("check", "p11 admin refusal"),
    }
    for entry, (test_entry, neg_reason) in admin_map.items():
        for mkind, mode, reason in [
            ("premigration_crash", "premigration", "pre-migration schema compatibility failed"),
            ("primary_only", "secondary_composite", neg_reason),
            ("omit_request_kind", "request_only_composite", neg_reason),
        ]:
            key = f"admin_{entry}_{mkind}"
            mut = make_variant_helper(f"_p11_mut_{key}", mkind)
            patched = mut + once(
                admin_ref,
                f"_p11_admin_blocked_{entry} = _p11_admin_blocked_base",
                f"_p11_admin_blocked_{entry} = _p11_mut_{key}",
            )
            EXPECT[key] = [(node(admin_fn, f"{test_entry}-{mode}"), reason)]
            yield key, db_ref, egp_ref, user_ref, patched

    for mkind, mode in [
        ("broken_decoder", "secondary_composite"),
        ("strict_multiitem", "multi_legacy"),
        ("kind_collision", "wallet_collision"),
        ("nonfixed_strict", "nonfixed_secondary"),
    ]:
        key = f"admin_{mkind}"
        mut = make_variant_helper(f"_p11_mut_{key}", mkind)
        patched = mut + once(
            admin_ref,
            "_p11_admin_blocked_view = _p11_admin_blocked_base",
            f"_p11_admin_blocked_view = _p11_mut_{key}",
        )
        EXPECT[key] = [(node(admin_fn, f"view-{mode}"), "")]
        yield key, db_ref, egp_ref, user_ref, patched

    key = "admin_show_page_limited"
    patched = change_fn(
        admin_ref,
        "_show_invoices",
        lambda s: once(
            s,
            "await asyncio.to_thread(_p11_admin_all_invoices, db)",
            "(await asyncio.to_thread(_p11_admin_all_invoices, db))[:50]",
        ),
    )
    EXPECT[key] = [(node(admin_fn, "list_outside-secondary_composite"), "p11 admin mixed listing refuses before global housekeeping")]
    yield key, db_ref, egp_ref, user_ref, patched

    key = "admin_show_late_housekeeping"
    patched = change_fn(admin_ref, "_show_invoices", lambda s: once(s, ADMIN_SHOW, "        invoices = await _load_invoices(key)\n" + ADMIN_SHOW))
    EXPECT[key] = [(node(admin_fn, "list-secondary_composite"), "p11 admin mixed listing refuses before global housekeeping")]
    yield key, db_ref, egp_ref, user_ref, patched

    key = "admin_view_late"
    render_line = "        await replace_admin_view(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))"
    patched = change_fn(admin_ref, "cb_view_xgw_invoice", lambda s: once(once(s, ADMIN_VIEW_GATE, ""), render_line, render_line + "\n" + ADMIN_VIEW_GATE.rstrip()))
    EXPECT[key] = [(node(admin_fn, "view-secondary_composite"), "p11 admin refusal before render")]
    yield key, db_ref, egp_ref, user_ref, patched

    key = "admin_cancel_late"
    del_line = "        await asyncio.to_thread(db.cancel_and_delete_extra_invoice, invoice_id)"
    patched = change_fn(admin_ref, "cb_cancel_xgw_invoice", lambda s: once(once(s, ADMIN_CANCEL_GATE, ""), del_line, del_line + "\n" + ADMIN_CANCEL_GATE.rstrip()))
    EXPECT[key] = [(node(admin_fn, "cancel-secondary_composite"), "p11 admin refusal before render")]
    yield key, db_ref, egp_ref, user_ref, patched

    key = "admin_check_late"
    chk_ack = '        await call.answer("در حال بررسی...")'
    patched = change_fn(admin_ref, "cb_check_xgw_invoice", lambda s: once(once(s, ADMIN_CHECK_GATE, ""), chk_ack, chk_ack + "\n" + ADMIN_CHECK_GATE.rstrip()))
    EXPECT[key] = [(node(admin_fn, "check-secondary_composite"), "p11 admin refusal before render")]
    yield key, db_ref, egp_ref, user_ref, patched
