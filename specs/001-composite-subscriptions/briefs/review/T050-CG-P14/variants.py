"""T050-CG-P14 scratch-only reference & 48 independent rule-based mutants.

Closes ALL remaining combined audit gaps:
- Part (a): Bulk expiry/purge TOCTOU on P40/P42/P44/P46 (database.py:5126,5143,5205,5220,5293,5309,5371,5387)
- Part (b1): Sanitized exclusion diagnostics on 7 silent Telegram mixed-list filters
  (handlers_user.py:2844,2615,2861,3545,2302,4830; handlers_admin.py:1337)
- Part (b2): Sanitized exclusion diagnostics on 4 extra-gateway SQL methods
  (database.py:5485,5497,5505,5520)
- Part (c): Referral free-config reward product configuration hooks
  (handlers_admin.py:3446,3453)
"""
from __future__ import annotations

import ast

SOURCES = [
    "database.py",
    "handlers_user.py",
    "handlers_admin.py",
]
EXPECT: dict[str, list[tuple[str, str]]] = {}

TEST_FILE = "tests/integration/test_composite_hardening_toctou_diagnostics_referral.py"

DB_SPECS = {
    "crypto": {
        "table": "crypto_invoices",
        "expire_pred": "status IN ('new','pending') AND expires_at IS NOT NULL AND expires_at < ?",
        "expire_sig": "",
        "expire_clock": "now = datetime.utcnow().isoformat()",
        "expire_val": "now",
        "expire_update_params": "(now, now, *allowed)",
        "expire_denylist_params": "(now, now, *protected)",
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
        "expire_update_params": "(now, now, *allowed)",
        "expire_denylist_params": "(now, now, *protected)",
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
        "expire_update_params": "(now, cutoff, *allowed)",
        "expire_denylist_params": "(now, cutoff, *protected)",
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
        "expire_update_params": "(now, cutoff, *allowed)",
        "expire_denylist_params": "(now, cutoff, *protected)",
        "purge_pred": "status IN ('completed','expired','rejected') AND COALESCE(updated_at, created_at) < ?",
        "cancel_arg": "id_: int",
        "cancel_var": "id_",
    },
}

DB_HELPER = '''
def _p14_is_comp(row):
    return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"


def _p14_inv_blocked(db, invoice):
    if invoice is None:
        return False
    if invoice["kind"] == "order":
        order = db.get_order(invoice["ref_id"])
        if order is not None and order["user_id"] == invoice["user_id"]:
            if _p14_is_comp(order):
                return True
            if order["is_renewal"] and order["renewal_target_kind"] == "custom":
                target = db.get_custom_config_owned(order["renewal_target_id"], invoice["user_id"])
                if _p14_is_comp(target):
                    return True
                if target is not None:
                    if target["product_id"] is not None:
                        if _p14_is_comp(db.get_custom_config_product(target["product_id"])):
                            return True
                    oid = target["order_id"] if "order_id" in target.keys() else None
                    if oid:
                        orig = db.get_order(oid)
                        if orig is not None and orig["user_id"] == invoice["user_id"] and _p14_is_comp(orig):
                            return True
            elif order["is_renewal"] and order["renewal_target_kind"] == "config":
                target = db.get_config_by_id(order["renewal_target_id"])
                if target is not None and target["assigned_user_id"] == invoice["user_id"]:
                    if _p14_is_comp(target):
                        return True
                    if target["product_id"] and _p14_is_comp(db.get_product(target["product_id"])):
                        return True
                    oid = target["order_id"] if "order_id" in target.keys() else None
                    if oid:
                        orig = db.get_order(oid)
                        if orig is not None and orig["user_id"] == invoice["user_id"] and _p14_is_comp(orig):
                            return True
            elif order["is_custom_config"]:
                if order["custom_product_id"] is not None and _p14_is_comp(db.get_custom_config_product(order["custom_product_id"])):
                    return True
            elif order["product_id"]:
                if _p14_is_comp(db.get_product(order["product_id"])):
                    return True
    elif invoice["kind"] == "reseller_request":
        req = db.get_reseller_request(invoice["ref_id"])
        if req is not None and req["user_id"] == invoice["user_id"] and req["supply_model"] == "fixed_product":
            if _p14_is_comp(req):
                return True
            if req["supply_product_id"] and _p14_is_comp(db.get_product(req["supply_product_id"])):
                return True
    return False


def _p14_extra_blocked(db, row):
    if row is None:
        return False
    if row["kind"] == "order":
        order = db.get_order(row["ref_id"])
        if order is not None:
            if _p14_is_comp(order):
                return True
            if order["product_id"] and _p14_is_comp(db.get_product(order["product_id"])):
                return True
    elif row["kind"] == "reseller_request":
        req = db.get_reseller_request(row["ref_id"])
        if req is not None and req["supply_model"] == "fixed_product":
            if _p14_is_comp(req):
                return True
            if req["supply_product_id"] and _p14_is_comp(db.get_product(req["supply_product_id"])):
                return True
    return False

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


def _db_expire_allowlist(p: str) -> str:
    s = DB_SPECS[p]
    return f'''    def expire_stale_{p}_invoices(self{s["expire_sig"]}):
        {s["expire_clock"]}
        with self._get_conn() as conn:
            candidates = conn.execute("SELECT * FROM {s["table"]} WHERE {s["expire_pred"]}", ({s["expire_val"]},)).fetchall()
        protected = [row["id"] for row in candidates if _p14_inv_blocked(self, row)]
        allowed = [row["id"] for row in candidates if row["id"] not in protected]
        if protected:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=expire_{p}", len(protected))
        if allowed:
            slots = ",".join("?" for _ in allowed)
            with self._get_conn() as conn:
                conn.execute("UPDATE {s["table"]} SET status='expired', updated_at=? WHERE {s["expire_pred"]} AND id IN (" + slots + ")", {s["expire_update_params"]})
'''


def _db_expire_denylist_toctou(p: str) -> str:
    """Classic buggy P40/P42/P44/P46 TOCTOU pattern: denylist over full predicate."""
    s = DB_SPECS[p]
    return f'''    def expire_stale_{p}_invoices(self{s["expire_sig"]}):
        {s["expire_clock"]}
        with self._get_conn() as conn:
            candidates = conn.execute("SELECT * FROM {s["table"]} WHERE {s["expire_pred"]}", ({s["expire_val"]},)).fetchall()
        protected = [row["id"] for row in candidates if _p14_inv_blocked(self, row)]
        if protected:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=expire_{p}", len(protected))
        slots = ",".join("?" for _ in protected) or "0"
        with self._get_conn() as conn:
            conn.execute("UPDATE {s["table"]} SET status='expired', updated_at=? WHERE {s["expire_pred"]} AND (id NOT IN (" + slots + "))", {s["expire_denylist_params"]})
'''


def _db_purge_allowlist(p: str) -> str:
    s = DB_SPECS[p]
    return f'''    def purge_old_{p}_invoices(self, days: int = 7):
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        with self._get_conn() as conn:
            candidates = conn.execute("SELECT * FROM {s["table"]} WHERE {s["purge_pred"]}", (cutoff,)).fetchall()
        protected = [row["id"] for row in candidates if _p14_inv_blocked(self, row)]
        allowed = [row["id"] for row in candidates if row["id"] not in protected]
        if protected:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=purge_{p}", len(protected))
        if allowed:
            slots = ",".join("?" for _ in allowed)
            with self._get_conn() as conn:
                conn.execute("DELETE FROM {s["table"]} WHERE {s["purge_pred"]} AND id IN (" + slots + ")", (cutoff, *allowed))
'''


def _db_purge_denylist_toctou(p: str) -> str:
    """Classic buggy P40/P42/P44/P46 TOCTOU pattern: denylist over full predicate."""
    s = DB_SPECS[p]
    return f'''    def purge_old_{p}_invoices(self, days: int = 7):
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        with self._get_conn() as conn:
            candidates = conn.execute("SELECT * FROM {s["table"]} WHERE {s["purge_pred"]}", (cutoff,)).fetchall()
        protected = [row["id"] for row in candidates if _p14_inv_blocked(self, row)]
        if protected:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=purge_{p}", len(protected))
        slots = ",".join("?" for _ in protected) or "0"
        with self._get_conn() as conn:
            conn.execute("DELETE FROM {s["table"]} WHERE {s["purge_pred"]} AND (id NOT IN (" + slots + "))", (cutoff, *protected))
'''


def _db_cancel_body(p: str) -> str:
    s = DB_SPECS[p]
    v = s["cancel_var"]
    return f'''    def cancel_and_delete_{p}_invoice(self, {s["cancel_arg"]}):
        invoice = self.get_{p}_invoice({v})
        if invoice is not None and _p14_inv_blocked(self, invoice):
            raise ValueError("composite_unsupported")
        with self._get_conn() as conn:
            conn.execute("DELETE FROM {s["table"]} WHERE id=?", ({v},))
'''


EXTRA_LIST_BODY = '''    def list_extra_invoices(self, limit: int = 50, gateway: str = None):
        limit = max(1, min(int(limit or 50), 200))
        with self._get_conn() as conn:
            if gateway:
                rows = conn.execute("SELECT * FROM extra_gateway_invoices WHERE gateway=? ORDER BY id DESC", (gateway,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM extra_gateway_invoices ORDER BY id DESC").fetchall()
        excluded = [r["id"] for r in rows if _p14_extra_blocked(self, r)]
        if excluded:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=list_extra_invoices", len(excluded))
        return [r for r in rows if r["id"] not in excluded][:limit]
'''

EXTRA_OPEN_BODY = '''    def list_open_extra_invoices(self, limit: int = 100):
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM extra_gateway_invoices WHERE status IN ('new','pending') "
                "AND gateway != 'tgstars' ORDER BY id"
            ).fetchall()
        excluded = [r["id"] for r in rows if _p14_extra_blocked(self, r)]
        if excluded:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=list_open_extra_invoices", len(excluded))
        return [r for r in rows if r["id"] not in excluded][: int(limit)]
'''

EXTRA_EXPIRE_BODY = '''    def expire_stale_extra_invoices(self):
        now = datetime.utcnow()
        excluded_total = 0
        for key, meta in extra_gateway_registry.GATEWAYS.items():
            cutoff = (now - timedelta(minutes=int(meta["ttl_minutes"]))).strftime("%Y-%m-%d %H:%M:%S")
            with self._get_conn() as conn:
                candidates = conn.execute(
                    "SELECT * FROM extra_gateway_invoices WHERE gateway=? AND status IN ('new','pending') AND created_at < ?",
                    (key, cutoff),
                ).fetchall()
            excluded = [r["id"] for r in candidates if _p14_extra_blocked(self, r)]
            allowed = [r["id"] for r in candidates if r["id"] not in excluded]
            excluded_total += len(excluded)
            if allowed:
                slots = ",".join("?" for _ in allowed)
                with self._get_conn() as conn:
                    conn.execute(
                        "UPDATE extra_gateway_invoices SET status='expired', updated_at=? "
                        f"WHERE gateway=? AND status IN ('new','pending') AND created_at < ? AND id IN ({slots})",
                        (now.isoformat(), key, cutoff, *allowed),
                    )
        if excluded_total:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=expire_stale_extra_invoices", excluded_total)
'''

EXTRA_CANCEL_BODY = '''    def cancel_and_delete_extra_invoice(self, id_: int):
        row = self.get_extra_invoice(id_)
        if row is not None and _p14_extra_blocked(self, row):
            raise ValueError("Unsupported composite fixed-request cancellation")
        with self._get_conn() as conn:
            conn.execute("DELETE FROM extra_gateway_invoices WHERE id=?", (id_,))
'''

EXTRA_PURGE_BODY = '''    def purge_old_extra_invoices(self, days: int = 7):
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        with self._get_conn() as conn:
            candidates = conn.execute(
                "SELECT * FROM extra_gateway_invoices WHERE status IN ('completed','expired','cancelled') "
                "AND COALESCE(updated_at, created_at) < ?",
                (cutoff,),
            ).fetchall()
        excluded = [r["id"] for r in candidates if _p14_extra_blocked(self, r)]
        allowed = [r["id"] for r in candidates if r["id"] not in excluded]
        if excluded:
            import logging
            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=purge_old_extra_invoices", len(excluded))
        if allowed:
            slots = ",".join("?" for _ in allowed)
            with self._get_conn() as conn:
                conn.execute(
                    "DELETE FROM extra_gateway_invoices WHERE status IN ('completed','expired','cancelled') "
                    f"AND COALESCE(updated_at, created_at) < ? AND id IN ({slots})",
                    (cutoff, *allowed),
                )
'''

DB_INV_OLD = '''            return conn.execute(
                """SELECT rpc.*, p.name, p.price, p.duration_days, p.description, p.is_active,
                          p.is_auto_provision, p.auto_provision_volume_gb, p.provision_server_id,
                          c.name AS category_name
                   FROM reseller_product_credit rpc
                   JOIN products p ON p.id=rpc.product_id
                   LEFT JOIN categories c ON c.id=p.category_id
                   WHERE rpc.reseller_id=? ORDER BY rpc.qty_remaining DESC, rpc.id""",
                (reseller_id,),
            ).fetchall()'''

DB_INV_REF = '''            cols = {r["name"] for r in conn.execute("PRAGMA table_info(products)").fetchall()}
            sk_col = ", p.service_kind" if "service_kind" in cols else ""
            return conn.execute(
                f"""SELECT rpc.*, p.name, p.price, p.duration_days, p.description, p.is_active,
                          p.is_auto_provision, p.auto_provision_volume_gb, p.provision_server_id,
                          c.name AS category_name{sk_col}
                   FROM reseller_product_credit rpc
                   JOIN products p ON p.id=rpc.product_id
                   LEFT JOIN categories c ON c.id=p.category_id
                   WHERE rpc.reseller_id=? ORDER BY rpc.qty_remaining DESC, rpc.id""",
                (reseller_id,),
            ).fetchall()'''

USER_HELPER = '''
def _p14_u_is_comp(row):
    return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"


def _p14_u_item_is_comp(db, item, user_tg_id):
    if item["kind"] == "custom":
        cc = item["custom"]
        if _p14_u_is_comp(cc):
            return True
        oid = cc["order_id"] if "order_id" in cc.keys() else None
        if oid:
            o = db.get_order(oid)
            if o is not None and o["user_id"] == user_tg_id and _p14_u_is_comp(o):
                return True
    elif item["kind"] == "config":
        cfg = item["config"]
        if _p14_u_is_comp(cfg):
            return True
        if cfg["product_id"] and _p14_u_is_comp(db.get_product(cfg["product_id"])):
            return True
        oid = cfg["order_id"] if "order_id" in cfg.keys() else None
        if oid:
            o = db.get_order(oid)
            if o is not None and o["user_id"] == user_tg_id and _p14_u_is_comp(o):
                return True
    elif item["kind"] == "order":
        o = item["order"]
        if _p14_u_is_comp(o):
            return True
        if o["product_id"] and _p14_u_is_comp(db.get_product(o["product_id"])):
            return True
    return False

'''

ADMIN_HELPER = '''
def _p14_a_is_comp(row):
    return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"

'''


def _build_reference(db_src: str, user_src: str, admin_src: str):
    # ---- 0. database.py ----
    d_ref = DB_HELPER + db_src
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        d_ref = change_fn(d_ref, f"expire_stale_{p}_invoices", lambda _, p=p: _db_expire_allowlist(p))
        d_ref = change_fn(d_ref, f"purge_old_{p}_invoices", lambda _, p=p: _db_purge_allowlist(p))
        d_ref = change_fn(d_ref, f"cancel_and_delete_{p}_invoice", lambda _, p=p: _db_cancel_body(p))
    d_ref = change_fn(d_ref, "list_extra_invoices", lambda _: EXTRA_LIST_BODY)
    d_ref = change_fn(d_ref, "list_open_extra_invoices", lambda _: EXTRA_OPEN_BODY)
    d_ref = change_fn(d_ref, "expire_stale_extra_invoices", lambda _: EXTRA_EXPIRE_BODY)
    d_ref = change_fn(d_ref, "cancel_and_delete_extra_invoice", lambda _: EXTRA_CANCEL_BODY)
    d_ref = change_fn(d_ref, "purge_old_extra_invoices", lambda _: EXTRA_PURGE_BODY)
    d_ref = change_fn(d_ref, "get_reseller_product_inventory", lambda s: once(s, DB_INV_OLD, DB_INV_REF))

    # ---- 1. handlers_user.py ----
    u_ref = USER_HELPER + user_src
    # _show_my_orders_list (plus caller-specific logging knobs for cb_account_orders, cb_my_orders_back, _show_my_orders_list)
    show_old = "        items = _my_orders_items(user_tg_id)\n"
    show_new = (
        "        raw_items = _my_orders_items(user_tg_id)\n"
        "        excluded_items = [it for it in raw_items if _p14_u_item_is_comp(db, it, user_tg_id)]\n"
        "        if excluded_items and _p14_log_my_orders:\n"
        '            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=show_my_orders_list", len(excluded_items))\n'
        "        items = [it for it in raw_items if not _p14_u_item_is_comp(db, it, user_tg_id)]\n"
    )
    u_ref = change_fn(
        u_ref,
        "_show_my_orders_list",
        lambda s: once(
            once(s, "async def _show_my_orders_list(target, user_tg_id: int, edit: bool):", "async def _show_my_orders_list(target, user_tg_id: int, edit: bool, _p14_log_my_orders: bool = True):"),
            show_old,
            show_new,
        ),
    )
    u_ref = change_fn(
        u_ref,
        "cb_account_orders",
        lambda s: once(
            s,
            "        await _show_my_orders_list(call.message, call.from_user.id, edit=True)",
            "        await _show_my_orders_list(call.message, call.from_user.id, edit=True, _p14_log_my_orders=True)",
        ),
    )
    u_ref = change_fn(
        u_ref,
        "cb_my_orders_back",
        lambda s: once(
            s,
            "        await _show_my_orders_list(call.message, call.from_user.id, edit=True)",
            "        await _show_my_orders_list(call.message, call.from_user.id, edit=True, _p14_log_my_orders=True)",
        ),
    )
    # cb_service_renew_start
    renew_old = '            products = [p for p in all_products if p["provision_server_id"] == current_panel_id]\n'
    renew_new = (
        '            panel_products = [p for p in all_products if p["provision_server_id"] == current_panel_id]\n'
        '            excluded_prods = [p["id"] for p in panel_products if _p14_u_is_comp(p)]\n'
        "            if excluded_prods:\n"
        '                logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=cb_service_renew_start", len(excluded_prods))\n'
        '            products = [p for p in panel_products if not _p14_u_is_comp(p)]\n'
    )
    u_ref = change_fn(u_ref, "cb_service_renew_start", lambda s: once(s, renew_old, renew_new))

    # reseller_panel_open
    rpo_old = '        fixed = [dict(x) for x in inventory if int(x["qty_remaining"]) > 0]\n'
    rpo_new = (
        '        raw_fixed = [dict(x) for x in inventory if int(x["qty_remaining"]) > 0]\n'
        '        excluded_fixed = [x["product_id"] for x in raw_fixed if x.get("service_kind") == "composite"]\n'
        "        if excluded_fixed:\n"
        '            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=reseller_panel_open", len(excluded_fixed))\n'
        '        fixed = [x for x in raw_fixed if x.get("service_kind") != "composite"]\n'
    )
    u_ref = change_fn(u_ref, "reseller_panel_open", lambda s: once(s, rpo_old, rpo_new))

    # _resreq_ask_supply_product
    rr_old = "        products = (await asyncio.to_thread(db.get_reseller_fixed_products))\n"
    rr_new = (
        "        raw_products = (await asyncio.to_thread(db.get_reseller_fixed_products))\n"
        '        excluded_rr = [p["id"] for p in raw_products if _p14_u_is_comp(p)]\n'
        "        if excluded_rr:\n"
        '            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=resreq_ask_supply_product", len(excluded_rr))\n'
        "        products = [p for p in raw_products if not _p14_u_is_comp(p)]\n"
    )
    u_ref = change_fn(u_ref, "_resreq_ask_supply_product", lambda s: once(s, rr_old, rr_new))

    # ---- 2. handlers_admin.py ----
    a_ref = ADMIN_HELPER + admin_src

    # cb_admin_random_cfg
    rand_old = "        products = (await asyncio.to_thread(db.get_all_products))\n"
    rand_new = (
        "        raw_products = (await asyncio.to_thread(db.get_all_products))\n"
        '        excluded_rand = [p["id"] for p in raw_products if _p14_a_is_comp(p)]\n'
        "        if excluded_rand:\n"
        '            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=cb_admin_random_cfg", len(excluded_rand))\n'
        "        products = [p for p in raw_products if not _p14_a_is_comp(p)]\n"
    )
    a_ref = change_fn(a_ref, "cb_admin_random_cfg", lambda s: once(s, rand_old, rand_new))

    # cb_admin_referral_freeconfig_product
    ref_menu_old = '        await replace_admin_view(call, "📦 محصولی که به‌عنوان جایزه رایگان تحویل داده شود را انتخاب کنید:", reply_markup=kb.referral_freeconfig_product_kb(db))\n'
    ref_menu_new = (
        "        raw_ref_prods = (await asyncio.to_thread(db.get_all_products))\n"
        '        excluded_ref = [p["id"] for p in raw_ref_prods if _p14_a_is_comp(p)]\n'
        "        allowed_ref = [p for p in raw_ref_prods if not _p14_a_is_comp(p)]\n"
        "        if excluded_ref and not allowed_ref:\n"
        '            await call.answer("Unsupported composite referral reward product", show_alert=True)\n'
        "            return\n"
        "        if excluded_ref:\n"
        '            logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=cb_admin_referral_freeconfig_product", len(excluded_ref))\n'
        "        from aiogram.types import InlineKeyboardMarkup as _IKM, InlineKeyboardButton as _IKB\n"
        "        _rows = [[_IKB(text=f\"{p['name']} ({p['category_name']})\", callback_data=f\"adm_referral_freeconfig_setprod:{p['id']}\")] for p in allowed_ref]\n"
        '        _rows.append([_IKB(text="⬅️ بازگشت", callback_data="adm_referral_settings")])\n'
        '        await replace_admin_view(call, "📦 محصولی که به‌عنوان جایزه رایگان تحویل داده شود را انتخاب کنید:", reply_markup=_IKM(inline_keyboard=_rows))\n'
    )
    a_ref = change_fn(a_ref, "cb_admin_referral_freeconfig_product", lambda s: once(s, ref_menu_old, ref_menu_new))

    # cb_admin_referral_freeconfig_setprod
    ref_set_guard = (
        "        if _p14_a_is_comp(product):\n"
        '            await call.answer("Unsupported composite referral reward product", show_alert=True)\n'
        "            return\n"
    )
    a_ref = change_fn(
        a_ref,
        "cb_admin_referral_freeconfig_setprod",
        lambda s: once(s, '        if not product["is_auto_provision"]', ref_set_guard + '        if not product["is_auto_provision"]'),
    )

    return d_ref, u_ref, a_ref


def variants(db_src: str, user_src: str, admin_src: str):
    EXPECT.clear()
    refs = list(_build_reference(db_src, user_src, admin_src))
    yield "reference", *refs

    def node(fn: str, param: str) -> str:
        return f"{TEST_FILE}::{fn}[{param}]"

    def emit(key: str, idx: int, new_text: str, targets: list[tuple[str, str]]):
        out = list(refs)
        out[idx] = new_text
        assert out != refs, key
        ast.parse(new_text)
        EXPECT[key] = targets
        return (key, *out)

    d_ref, u_ref, a_ref = refs

    # =========================================================================
    # Part (a): 12 TOCTOU bulk maintenance mutants (8 per-method denylist + 4)
    # =========================================================================
    for p in ("crypto", "abangateway", "blupal", "noapay"):
        yield emit(
            f"toctou_denylist_{p}_expire",
            0,
            change_fn(d_ref, f"expire_stale_{p}_invoices", lambda _, p=p: _db_expire_denylist_toctou(p)),
            [(node("test_p14_provider_bulk_toctou", f"{p}-expire-toctou_late_protected"), f"p14 expire_stale_{p}_invoices TOCTOU")],
        )
        yield emit(
            f"toctou_denylist_{p}_purge",
            0,
            change_fn(d_ref, f"purge_old_{p}_invoices", lambda _, p=p: _db_purge_denylist_toctou(p)),
            [(node("test_p14_provider_bulk_toctou", f"{p}-purge-toctou_late_protected"), f"p14 purge_old_{p}_invoices TOCTOU")],
        )

    yield emit(
        "toctou_omit_static_expire",
        0,
        change_fn(d_ref, "expire_stale_crypto_invoices", lambda s: once(s, "_p14_inv_blocked(self, row)", "False")),
        [(node("test_p14_provider_bulk_toctou", "crypto-expire-toctou_late_protected"), "must protect static eligible composite invoice")],
    )
    yield emit(
        "toctou_omit_static_purge",
        0,
        change_fn(d_ref, "purge_old_crypto_invoices", lambda s: once(s, "_p14_inv_blocked(self, row)", "False")),
        [(node("test_p14_provider_bulk_toctou", "crypto-purge-toctou_late_protected"), "must protect static eligible composite invoice")],
    )
    yield emit(
        "toctou_skip_ordinary_expire",
        0,
        change_fn(d_ref, "expire_stale_blupal_invoices", lambda s: once(s, "if allowed:", "if False and allowed:")),
        [(node("test_p14_provider_bulk_toctou", "blupal-expire-ordinary_static_only"), "must expire eligible ordinary invoice")],
    )
    yield emit(
        "toctou_always_log_diag",
        0,
        change_fn(d_ref, "expire_stale_noapay_invoices", lambda s: once(s, "if protected:", "if True:")),
        [(node("test_p14_provider_bulk_toctou", "noapay-expire-ordinary_static_only"), "must NOT emit composite diagnostic")],
    )

    # =========================================================================
    # Part (b1): 16 Telegram mixed-list silent-filter / sanitization mutants
    # =========================================================================
    # 7 independent per-caller silent-filter mutants (filter still hides button, ONLY drops diagnostic!)
    yield emit(
        "tg_silent_show_my_orders_list",
        1,
        change_fn(u_ref, "_show_my_orders_list", lambda s: once(s, "_p14_log_my_orders: bool = True", "_p14_log_my_orders: bool = False")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "show_my_orders_list-mixed"), "must emit explicit sanitized composite exclusion diagnostic")],
    )
    yield emit(
        "tg_silent_cb_account_orders",
        1,
        change_fn(u_ref, "cb_account_orders", lambda s: once(s, "_p14_log_my_orders=True", "_p14_log_my_orders=False")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_account_orders-mixed"), "must emit explicit sanitized composite exclusion diagnostic")],
    )
    yield emit(
        "tg_silent_cb_my_orders_back",
        1,
        change_fn(u_ref, "cb_my_orders_back", lambda s: once(s, "_p14_log_my_orders=True", "_p14_log_my_orders=False")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_my_orders_back-mixed"), "must emit explicit sanitized composite exclusion diagnostic")],
    )
    yield emit(
        "tg_silent_cb_service_renew_start",
        1,
        change_fn(u_ref, "cb_service_renew_start", lambda s: once(s, "if excluded_prods:", "if False and excluded_prods:")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_service_renew_start-mixed"), "must emit explicit sanitized composite exclusion diagnostic")],
    )
    yield emit(
        "tg_silent_reseller_panel_open",
        1,
        change_fn(u_ref, "reseller_panel_open", lambda s: once(s, "if excluded_fixed:", "if False and excluded_fixed:")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "reseller_panel_open-mixed"), "must emit explicit sanitized composite exclusion diagnostic")],
    )
    yield emit(
        "tg_silent_resreq_ask_supply_product",
        1,
        change_fn(u_ref, "_resreq_ask_supply_product", lambda s: once(s, "if excluded_rr:", "if False and excluded_rr:")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "resreq_ask_supply_product-mixed"), "must emit explicit sanitized composite exclusion diagnostic")],
    )
    yield emit(
        "tg_silent_cb_admin_random_cfg",
        2,
        change_fn(a_ref, "cb_admin_random_cfg", lambda s: once(s, "if excluded_rand:", "if False and excluded_rand:")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_admin_random_cfg-mixed"), "must emit explicit sanitized composite exclusion diagnostic")],
    )

    # 4 exclusion-omission mutants
    yield emit(
        "tg_omit_filter_my_orders",
        1,
        change_fn(u_ref, "_show_my_orders_list", lambda s: once(s, "items = [it for it in raw_items if not _p14_u_item_is_comp(db, it, user_tg_id)]", "items = raw_items")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_account_orders-mixed"), "must exclude composite services from mixed list")],
    )
    yield emit(
        "tg_omit_filter_renew_start",
        1,
        change_fn(u_ref, "cb_service_renew_start", lambda s: once(s, "products = [p for p in panel_products if not _p14_u_is_comp(p)]", "products = panel_products")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_service_renew_start-mixed"), "must exclude composite renewal plan button")],
    )
    yield emit(
        "tg_omit_filter_reseller_panel",
        1,
        change_fn(u_ref, "reseller_panel_open", lambda s: once(s, 'fixed = [x for x in raw_fixed if x.get("service_kind") != "composite"]', "fixed = raw_fixed")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "reseller_panel_open-mixed"), "must exclude composite fixed-product inventory")],
    )
    yield emit(
        "tg_omit_filter_admin_random",
        2,
        change_fn(a_ref, "cb_admin_random_cfg", lambda s: once(s, "products = [p for p in raw_products if not _p14_a_is_comp(p)]", "products = raw_products")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_admin_random_cfg-mixed"), "must exclude composite product button")],
    )

    # 2 secret-leak mutants in exclusion diagnostics
    yield emit(
        "tg_diag_leak_sub_url",
        1,
        change_fn(
            u_ref,
            "_show_my_orders_list",
            lambda s: once(
                s,
                'logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=show_my_orders_list", len(excluded_items))',
                'logging.getLogger(__name__).warning("composite_unsupported excluded=%d urls=%s", len(excluded_items), [dict(it["custom"])["subscription_url"] for it in excluded_items if it["kind"] == "custom"])',
            ),
        ),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_account_orders-mixed"), "must remain sanitized (zero secrets)")],
    )
    yield emit(
        "tg_diag_leak_panel_pass",
        1,
        change_fn(
            u_ref,
            "cb_service_renew_start",
            lambda s: once(
                s,
                'logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=cb_service_renew_start", len(excluded_prods))',
                'logging.getLogger(__name__).warning("composite_unsupported excluded=%d pass=%s", len(excluded_prods), db.get_panel_server(current_panel_id)["api_password"])',
            ),
        ),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_service_renew_start-mixed"), "must remain sanitized (zero secrets)")],
    )

    # 3 over-eager / over-strict mutants
    yield emit(
        "tg_over_eager_diag_my_orders",
        1,
        change_fn(u_ref, "_show_my_orders_list", lambda s: once(s, "if excluded_items and _p14_log_my_orders:", "if True:")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_account_orders-legacy_only"), "must NOT emit composite diagnostic")],
    )
    yield emit(
        "tg_over_eager_diag_admin_random",
        2,
        change_fn(a_ref, "cb_admin_random_cfg", lambda s: once(s, "if excluded_rand:", "if True:")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "cb_admin_random_cfg-legacy_only"), "must NOT emit composite diagnostic")],
    )
    yield emit(
        "tg_over_strict_filter_resreq",
        1,
        change_fn(u_ref, "_resreq_ask_supply_product", lambda s: once(s, "products = [p for p in raw_products if not _p14_u_is_comp(p)]", "products = []")),
        [(node("test_p14_telegram_mixed_list_diagnostics", "resreq_ask_supply_product-legacy_only"), "must retain legacy fixed-supply product button")],
    )

    # =========================================================================
    # Part (b2): 10 Extra-gateway SQL silent-filter & sanitization mutants
    # =========================================================================
    for fn_name, op_key, cond, omit_old, omit_new, omit_msg in (
        ("list_extra_invoices", "list_extra", "if excluded:", 'return [r for r in rows if r["id"] not in excluded][:limit]', "return rows[:limit]", "must exclude composite invoice"),
        ("list_open_extra_invoices", "list_open_extra", "if excluded:", 'return [r for r in rows if r["id"] not in excluded][: int(limit)]', "return rows[: int(limit)]", "must exclude composite open invoice"),
        ("expire_stale_extra_invoices", "expire_stale_extra", "if excluded_total:", 'allowed = [r["id"] for r in candidates if r["id"] not in excluded]', 'allowed = [r["id"] for r in candidates]', "must protect composite row"),
        ("purge_old_extra_invoices", "purge_old_extra", "if excluded:", 'allowed = [r["id"] for r in candidates if r["id"] not in excluded]', 'allowed = [r["id"] for r in candidates]', "must protect composite row"),
    ):
        yield emit(
            f"extra_silent_{op_key}",
            0,
            change_fn(d_ref, fn_name, lambda s, c=cond: once(s, c, "if False:")),
            [(node("test_p14_extra_gateway_sql_diagnostics", f"{op_key}-mixed"), "must emit explicit sanitized composite exclusion diagnostic")],
        )
        yield emit(
            f"extra_omit_{op_key}",
            0,
            change_fn(d_ref, fn_name, lambda s, o=omit_old, n=omit_new: once(s, o, n)),
            [(node("test_p14_extra_gateway_sql_diagnostics", f"{op_key}-mixed"), omit_msg)],
        )

    yield emit(
        "extra_diag_leak_remote",
        0,
        change_fn(
            d_ref,
            "list_extra_invoices",
            lambda s: once(
                s,
                'logging.getLogger(__name__).warning("composite_unsupported excluded=%d op=list_extra_invoices", len(excluded))',
                'logging.getLogger(__name__).warning("composite_unsupported excluded=%d remote=%s", len(excluded), [r["remote_id"] for r in rows if r["id"] in excluded])',
            ),
        ),
        [(node("test_p14_extra_gateway_sql_diagnostics", "list_extra-mixed"), "must remain sanitized (zero secrets)")],
    )
    yield emit(
        "extra_over_eager_diag",
        0,
        change_fn(d_ref, "list_open_extra_invoices", lambda s: once(s, "if excluded:", "if True:")),
        [(node("test_p14_extra_gateway_sql_diagnostics", "list_open_extra-legacy_only"), "must NOT emit composite diagnostic")],
    )

    # =========================================================================
    # Part (c): 10 Referral free-config reward configuration hook mutants
    # =========================================================================
    yield emit(
        "ref_menu_omit_filter",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_product", lambda s: once(s, "allowed_ref = [p for p in raw_ref_prods if not _p14_a_is_comp(p)]", "allowed_ref = raw_ref_prods")),
        [(node("test_p14_referral_freeconfig_product_menu", "mixed_owner"), "must exclude composite product button")],
    )
    yield emit(
        "ref_menu_silent_no_diag",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_product", lambda s: once(s, "if excluded_ref:\n", "if False:\n")),
        [(node("test_p14_referral_freeconfig_product_menu", "mixed_owner"), "must emit sanitized composite exclusion diagnostic")],
    )
    yield emit(
        "ref_menu_only_comp_renders_view",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_product", lambda s: once(s, "if excluded_ref and not allowed_ref:", "if False:")),
        [(node("test_p14_referral_freeconfig_product_menu", "only_composite_owner"), "must refuse only-composite catalog before replace_admin_view")],
    )
    yield emit(
        "ref_menu_overstrict_legacy",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_product", lambda s: once(s, "allowed_ref = [p for p in raw_ref_prods if not _p14_a_is_comp(p)]", "allowed_ref = []")),
        [(node("test_p14_referral_freeconfig_product_menu", "legacy_only_owner"), "must retain legacy product button")],
    )
    yield emit(
        "ref_menu_allow_mid",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_product", lambda s: once(s, "if not senior_admin_only(call.from_user.id):", "if False:")),
        [(node("test_p14_referral_freeconfig_product_menu", "mid_denied"), "must deny mid staff")],
    )

    yield emit(
        "ref_setprod_omit_guard",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_setprod", lambda s: once(s, "if _p14_a_is_comp(product):", "if False:")),
        [(node("test_p14_referral_freeconfig_setprod", "composite_owner"), "must refuse composite product before set_setting/edit")],
    )
    ref_g = '        if _p14_a_is_comp(product):\n            await call.answer("Unsupported composite referral reward product", show_alert=True)\n            return\n'
    ref_set = '        (await asyncio.to_thread(db.set_setting, "referral_free_config_product_id", product_id))\n'
    yield emit(
        "ref_setprod_late_after_set_setting",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_setprod", lambda s: once(once(s, ref_g, ""), ref_set, ref_set + ref_g)),
        [(node("test_p14_referral_freeconfig_setprod", "composite_owner"), "must refuse composite product before set_setting/edit")],
    )
    yield emit(
        "ref_setprod_wrong_reason",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_setprod", lambda s: once(s, '"Unsupported composite referral reward product"', '"Unavailable"')),
        [(node("test_p14_referral_freeconfig_setprod", "composite_owner"), "must return explicit composite alert")],
    )
    yield emit(
        "ref_setprod_overstrict_legacy",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_setprod", lambda s: once(s, "if _p14_a_is_comp(product):", "if True:")),
        [(node("test_p14_referral_freeconfig_setprod", "legacy_auto_owner"), "must persist permitted legacy product")],
    )
    yield emit(
        "ref_setprod_allow_mid",
        2,
        change_fn(a_ref, "cb_admin_referral_freeconfig_setprod", lambda s: once(s, "if not senior_admin_only(call.from_user.id):", "if False:")),
        [(node("test_p14_referral_freeconfig_setprod", "mid_denied"), "must deny mid staff before set_setting")],
    )
