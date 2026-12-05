"""T050-CG-P05 scratch-only executable reference and 42 independent rule-based mutants."""
from __future__ import annotations

import ast

SOURCES = [
    "miniapp/server.py",
    "handlers_user.py",
    "config_delivery.py",
]

PACKET = "tests/integration/test_composite_typed_order_receipt_delivery.py"


def once(source: str, old: str, new: str) -> str:
    count = source.count(old)
    assert count == 1, (old[:80], count)
    return source.replace(old, new, 1)


def edit_fn(source: str, fn: str, old: str, new: str) -> str:
    nodes = [
        n
        for n in ast.walk(ast.parse(source))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn
    ]
    assert len(nodes) == 1, (fn, len(nodes))
    node = nodes[0]
    lines = source.splitlines(True)
    body = "".join(lines[node.lineno - 1 : node.end_lineno])
    assert body.count(old) == 1, (fn, old[:80], body.count(old))
    return (
        "".join(lines[: node.lineno - 1])
        + body.replace(old, new, 1)
        + "".join(lines[node.end_lineno :])
    )


# ---------------------------------------------------------------------------
# 1. miniapp/server.py reference
# ---------------------------------------------------------------------------

MA_HELPER = """
def _p5_is_comp_rec(rec) -> bool:
    return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"


def _p5_order_is_composite(db, order) -> bool:
    if order is None:
        return False
    if _p5_is_comp_rec(order):
        return True
    if order["is_custom_config"]:
        cpid = order["custom_product_id"] if "custom_product_id" in order.keys() else None
        if cpid:
            cp = db.get_custom_config_product(cpid)
            if _p5_is_comp_rec(cp):
                return True
        return False
    if order["is_renewal"]:
        kind = order["renewal_target_kind"] if "renewal_target_kind" in order.keys() else None
        tid = order["renewal_target_id"] if "renewal_target_id" in order.keys() else None
        if kind == "custom" and tid:
            cc = db.get_custom_config_owned(tid, order["user_id"])
            if cc is not None:
                if _p5_is_comp_rec(cc):
                    return True
                cc_pid = cc["product_id"] if "product_id" in cc.keys() else None
                if cc_pid:
                    cc_src = cc["source"] if "source" in cc.keys() else "custom_config"
                    if cc_src == "test":
                        tp = db.get_test_config_plan(cc_pid)
                        if _p5_is_comp_rec(tp):
                            return True
                    else:
                        cp = db.get_custom_config_product(cc_pid)
                        if _p5_is_comp_rec(cp):
                            return True
        elif kind == "config" and tid:
            cfg = db.get_config_by_id(tid)
            if cfg is not None and cfg["assigned_user_id"] == order["user_id"]:
                if _p5_is_comp_rec(cfg):
                    return True
                if cfg["product_id"]:
                    prod = db.get_product(cfg["product_id"])
                    if _p5_is_comp_rec(prod):
                        return True
        return False
    if order["product_id"]:
        prod = db.get_product(order["product_id"])
        if _p5_is_comp_rec(prod):
            return True
    return False
"""

MA_GUARD = """    _p5_op = getattr(request.scope.get("endpoint"), "__name__", "")
    if _p5_op == "api_create_custom_config":
        _p5_body = await request.json()
        if _p5_is_comp_rec(_p5_body):
            raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported")
    elif _p5_op == "api_order_receipt":
        try:
            _p5_oid = int(request.path_params.get("order_id"))
        except (ValueError, TypeError):
            _p5_oid = None
        _p5_order = tenant.db.get_order(_p5_oid) if _p5_oid is not None else None
        if _p5_order is not None and _p5_order["user_id"] == tg_user["id"]:
            if _p5_order_is_composite(tenant.db, _p5_order):
                raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported")
"""


def build_miniapp_ref(src: str) -> str:
    src = once(
        src,
        "def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):",
        MA_HELPER
        + "\nasync def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):",
    )
    src = edit_fn(
        src,
        "get_verified_user",
        '    tg_user = result["user"]\n',
        '    tg_user = result["user"]\n' + MA_GUARD,
    )
    src = edit_fn(
        src,
        "api_order_receipt",
        "    order_id: int,\n",
        "    request: Request,\n    order_id: int,\n",
    )
    src = edit_fn(
        src,
        "api_order_receipt",
        "    tg_id, db, tenant = get_verified_user(x_init_data, tenant)",
        "    tg_id, db, tenant = await get_verified_user(request, x_init_data, tenant)",
    )
    return src


# ---------------------------------------------------------------------------
# 2. handlers_user.py reference (direct conn read preserves T050jh-ji/jd-je traces)
# ---------------------------------------------------------------------------

TG_HELPER = """
def _p5_tg_is_comp_rec(rec) -> bool:
    return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"


def _p5_tg_order_is_composite(db, order) -> bool:
    if order is None:
        return False
    if _p5_tg_is_comp_rec(order):
        return True
    with db._get_conn() as conn:
        if order["is_custom_config"]:
            cpid = order["custom_product_id"] if "custom_product_id" in order.keys() else None
            if cpid:
                cp = conn.execute("SELECT * FROM custom_config_products WHERE id=?", (cpid,)).fetchone()
                if _p5_tg_is_comp_rec(cp):
                    return True
            return False
        if order["is_renewal"]:
            kind = order["renewal_target_kind"] if "renewal_target_kind" in order.keys() else None
            tid = order["renewal_target_id"] if "renewal_target_id" in order.keys() else None
            if kind == "custom" and tid:
                cc = conn.execute(
                    "SELECT * FROM custom_configs WHERE id=? AND user_id=?",
                    (tid, order["user_id"]),
                ).fetchone()
                if cc is not None:
                    if _p5_tg_is_comp_rec(cc):
                        return True
                    cc_pid = cc["product_id"] if "product_id" in cc.keys() else None
                    if cc_pid:
                        cc_src = cc["source"] if "source" in cc.keys() else "custom_config"
                        if cc_src == "test":
                            tp = conn.execute("SELECT * FROM test_config_plans WHERE id=?", (cc_pid,)).fetchone()
                            if _p5_tg_is_comp_rec(tp):
                                return True
                        else:
                            cp = conn.execute("SELECT * FROM custom_config_products WHERE id=?", (cc_pid,)).fetchone()
                            if _p5_tg_is_comp_rec(cp):
                                return True
            elif kind == "config" and tid:
                cfg = conn.execute(
                    "SELECT * FROM configs WHERE id=? AND assigned_user_id=?",
                    (tid, order["user_id"]),
                ).fetchone()
                if cfg is not None:
                    if _p5_tg_is_comp_rec(cfg):
                        return True
                    if cfg["product_id"]:
                        prod = conn.execute("SELECT * FROM products WHERE id=?", (cfg["product_id"],)).fetchone()
                        if _p5_tg_is_comp_rec(prod):
                            return True
            return False
        if order["product_id"]:
            prod = conn.execute("SELECT * FROM products WHERE id=?", (order["product_id"],)).fetchone()
            if _p5_tg_is_comp_rec(prod):
                return True
    return False
"""

TG_FSM_GUARD = """        if await asyncio.to_thread(_p5_tg_order_is_composite, db, order):
            raise ValueError("composite_unsupported")

"""

TG_FALLBACK_GUARD = """        if order and await asyncio.to_thread(_p5_tg_order_is_composite, db, order):
            raise ValueError("composite_unsupported")

"""


def build_handlers_ref(src: str) -> str:
    src = once(src, "def create_user_router(", TG_HELPER + "\ndef create_user_router(")
    src = edit_fn(
        src,
        "receive_receipt",
        "        file_id, receipt_type = _receipt_payload(message)\n",
        TG_FSM_GUARD + "        file_id, receipt_type = _receipt_payload(message)\n",
    )
    src = edit_fn(
        src,
        "reseller_request_receipt_catch",
        "        if order:\n",
        TG_FALLBACK_GUARD + "        if order:\n",
    )
    return src


# ---------------------------------------------------------------------------
# 3. config_delivery.py reference
# ---------------------------------------------------------------------------

DEL_HELPER = """
def _p5_del_is_comp_rec(rec) -> bool:
    return rec is not None and "service_kind" in rec.keys() and rec["service_kind"] == "composite"


def _p5_del_order_is_composite(db, order) -> bool:
    if order is None:
        return False
    if _p5_del_is_comp_rec(order):
        return True
    is_custom = order["is_custom_config"] if "is_custom_config" in order.keys() else 0
    is_renewal = order["is_renewal"] if "is_renewal" in order.keys() else 0
    if is_custom:
        cpid = order["custom_product_id"] if "custom_product_id" in order.keys() else None
        if cpid:
            cp = db.get_custom_config_product(cpid)
            if _p5_del_is_comp_rec(cp):
                return True
        return False
    if is_renewal:
        kind = order["renewal_target_kind"] if "renewal_target_kind" in order.keys() else None
        tid = order["renewal_target_id"] if "renewal_target_id" in order.keys() else None
        if kind == "custom" and tid:
            cc = db.get_custom_config_owned(tid, order["user_id"])
            if cc is not None:
                if _p5_del_is_comp_rec(cc):
                    return True
                cc_pid = cc["product_id"] if "product_id" in cc.keys() else None
                if cc_pid:
                    cc_src = cc["source"] if "source" in cc.keys() else "custom_config"
                    if cc_src == "test":
                        tp = db.get_test_config_plan(cc_pid)
                        if _p5_del_is_comp_rec(tp):
                            return True
                    else:
                        cp = db.get_custom_config_product(cc_pid)
                        if _p5_del_is_comp_rec(cp):
                            return True
        elif kind == "config" and tid:
            cfg = db.get_config_by_id(tid)
            if cfg is not None and cfg["assigned_user_id"] == order["user_id"]:
                if _p5_del_is_comp_rec(cfg):
                    return True
                if cfg["product_id"]:
                    prod = db.get_product(cfg["product_id"])
                    if _p5_del_is_comp_rec(prod):
                        return True
        return False
    if order["product_id"]:
        prod = db.get_product(order["product_id"])
        if _p5_del_is_comp_rec(prod):
            return True
    return False
"""

DEL_GUARD = """    if db is not None and order_id is not None:
        _p5_ord = db.get_order(order_id)
        if _p5_del_order_is_composite(db, _p5_ord):
            raise ValueError("Composite records cannot use legacy delivery")
"""


def build_delivery_ref(src: str) -> str:
    src = once(src, "async def deliver_config_to_user(", DEL_HELPER + "\nasync def deliver_config_to_user(")
    src = edit_fn(
        src,
        "deliver_config_to_user",
        "    if isinstance(links, str):\n",
        DEL_GUARD + "    if isinstance(links, str):\n",
    )
    return src


# ---------------------------------------------------------------------------
# Expected kills per mutant
# ---------------------------------------------------------------------------

EXPECT: dict[str, list[tuple[str, str]]] = {
    # --- Mini App api_order_receipt (14 mutants) ---
    "ma_omit_custom_product": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[custom_product]", "200 == 403"),
    ],
    "ma_omit_renewal_custom_product": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[renewal_custom_product]", "200 == 403"),
    ],
    "ma_omit_renewal_test_plan": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[renewal_custom_test_plan]", "200 == 403"),
    ],
    "ma_omit_renewal_custom_row": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[renewal_custom_row]", "200 == 403"),
    ],
    "ma_omit_renewal_bank_product": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[renewal_bank_product]", "200 == 403"),
    ],
    "ma_omit_renewal_bank_row": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[renewal_bank_row]", "200 == 403"),
    ],
    "ma_post_upsert": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[custom_product]", "auth upsert ran before refusal"),
    ],
    "ma_after_photo_read": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[custom_product]", "photo.read() ran before refusal"),
    ],
    "ma_after_send": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[custom_product]", "send_photo_to_admins ran before refusal"),
    ],
    "ma_wrong_reason": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[custom_product]", "Unsupported order receipt"),
    ],
    "ma_leak_canary": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_associations_composite_refused[custom_product]", "SECRET-P5-"),
    ],
    "ma_custom_checks_products_collision": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_controls_and_nondisclosure[custom_product_collision_with_composite_catalog]", "403 == 200"),
    ],
    "ma_foreign_owner_disclosure": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_controls_and_nondisclosure[foreign_owner_composite_custom_no_disclosure]", "403 == 404"),
    ],
    "ma_foreign_renewal_target_unowned": [
        (f"{PACKET}::test_miniapp_order_receipt_typed_controls_and_nondisclosure[renewal_foreign_target_no_disclosure]", "403 == 200"),
    ],
    # --- Telegram receive_receipt & reseller_request_receipt_catch (16 mutants) ---
    "tg_omit_fsm_guard": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[ordinary_product-receive_receipt]", "DID NOT RAISE"),
    ],
    "tg_omit_fallback_guard": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[ordinary_product-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_omit_ordinary_product": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[ordinary_product-receive_receipt]", "DID NOT RAISE"),
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[ordinary_product-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_omit_custom_product": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[custom_product-receive_receipt]", "DID NOT RAISE"),
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[custom_product-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_omit_renewal_custom_product": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_custom_product-receive_receipt]", "DID NOT RAISE"),
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_custom_product-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_omit_renewal_test_plan": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_custom_test_plan-receive_receipt]", "DID NOT RAISE"),
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_custom_test_plan-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_omit_renewal_custom_row": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_custom_row-receive_receipt]", "DID NOT RAISE"),
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_custom_row-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_omit_renewal_bank_product": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_bank_product-receive_receipt]", "DID NOT RAISE"),
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_bank_product-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_omit_renewal_bank_row": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_bank_row-receive_receipt]", "DID NOT RAISE"),
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[renewal_bank_row-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_fsm_after_persist": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[ordinary_product-receive_receipt]", "assert"),
    ],
    "tg_fallback_swallowed_to_topup": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[ordinary_product-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_fallback_inside_error_try": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[ordinary_product-reseller_request_receipt_catch]", "DID NOT RAISE"),
    ],
    "tg_wrong_reason": [
        (f"{PACKET}::test_telegram_receipt_handlers_typed_associations_composite_refused[ordinary_product-receive_receipt]", "unsupported_order"),
    ],
    "tg_custom_checks_products_collision": [
        (f"{PACKET}::test_telegram_receipt_handlers_legacy_and_collision_controls[custom_product_collision_with_composite_catalog-receive_receipt]", "composite_unsupported"),
    ],
    "tg_renewal_test_checks_ccp_collision": [
        (f"{PACKET}::test_telegram_receipt_handlers_legacy_and_collision_controls[renewal_test_collision_with_composite_custom_product-receive_receipt]", "composite_unsupported"),
    ],
    "tg_foreign_renewal_target_unowned": [
        (f"{PACKET}::test_telegram_receipt_handlers_premigration_older_and_topup_controls[foreign_renewal_target_owned_check_both_handlers]", "composite_unsupported"),
    ],
    # --- config_delivery.py deliver_config_to_user (12 mutants) ---
    "del_omit_ordinary_product": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[ordinary_product]", "DID NOT RAISE"),
    ],
    "del_omit_custom_product": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[custom_product]", "DID NOT RAISE"),
    ],
    "del_omit_renewal_custom_product": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[renewal_custom_product]", "DID NOT RAISE"),
    ],
    "del_omit_renewal_test_plan": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[renewal_custom_test_plan]", "DID NOT RAISE"),
    ],
    "del_omit_renewal_custom_row": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[renewal_custom_row]", "DID NOT RAISE"),
    ],
    "del_omit_renewal_bank_product": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[renewal_bank_product]", "DID NOT RAISE"),
    ],
    "del_omit_renewal_bank_row": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[renewal_bank_row]", "DID NOT RAISE"),
    ],
    "del_after_qr_and_photo": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[custom_product]", "assert"),
    ],
    "del_wrong_reason": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[custom_product]", "did not match"),
    ],
    "del_leak_secret": [
        (f"{PACKET}::test_deliver_config_to_user_typed_associations_composite_refused[custom_product]", "SECRET-P5-"),
    ],
    "del_custom_checks_products_collision": [
        (f"{PACKET}::test_deliver_config_to_user_typed_collision_missing_and_premigration_controls[custom_product_collision_with_composite_catalog]", "Composite records cannot use legacy delivery"),
    ],
    "del_foreign_renewal_target_unowned": [
        (f"{PACKET}::test_deliver_config_to_user_typed_collision_missing_and_premigration_controls[renewal_missing_and_foreign_target_safe]", "Composite records cannot use legacy delivery"),
    ],
}


def variants(ma_base: str, tg_base: str, del_base: str):
    ma_ref = build_miniapp_ref(ma_base)
    tg_ref = build_handlers_ref(tg_base)
    del_ref = build_delivery_ref(del_base)

    yield "reference", ma_ref, tg_ref, del_ref

    # --- Mini App mutants (14) ---
    yield "ma_omit_custom_product", edit_fn(
        ma_ref,
        "_p5_order_is_composite",
        "            cp = db.get_custom_config_product(cpid)\n            if _p5_is_comp_rec(cp):\n                return True",
        "            pass",
    ), tg_ref, del_ref

    yield "ma_omit_renewal_custom_product", edit_fn(
        ma_ref,
        "_p5_order_is_composite",
        "                    else:\n                        cp = db.get_custom_config_product(cc_pid)\n                        if _p5_is_comp_rec(cp):\n                            return True",
        "                    else:\n                        pass",
    ), tg_ref, del_ref

    yield "ma_omit_renewal_test_plan", edit_fn(
        ma_ref,
        "_p5_order_is_composite",
        '                    if cc_src == "test":\n                        tp = db.get_test_config_plan(cc_pid)\n                        if _p5_is_comp_rec(tp):\n                            return True',
        '                    if cc_src == "test":\n                        tp = db.get_custom_config_product(cc_pid)\n                        if _p5_is_comp_rec(tp):\n                            return True',
    ), tg_ref, del_ref

    yield "ma_omit_renewal_custom_row", edit_fn(
        ma_ref,
        "_p5_order_is_composite",
        "            if cc is not None:\n                if _p5_is_comp_rec(cc):\n                    return True",
        "            if cc is not None:\n                if False:\n                    return True",
    ), tg_ref, del_ref

    yield "ma_omit_renewal_bank_product", edit_fn(
        ma_ref,
        "_p5_order_is_composite",
        '                if cfg["product_id"]:\n                    prod = db.get_product(cfg["product_id"])\n                    if _p5_is_comp_rec(prod):\n                        return True',
        '                if cfg["product_id"]:\n                    pass',
    ), tg_ref, del_ref

    yield "ma_omit_renewal_bank_row", edit_fn(
        ma_ref,
        "_p5_order_is_composite",
        '            if cfg is not None and cfg["assigned_user_id"] == order["user_id"]:\n                if _p5_is_comp_rec(cfg):\n                    return True',
        '            if cfg is not None and cfg["assigned_user_id"] == order["user_id"]:\n                if False:\n                    return True',
    ), tg_ref, del_ref

    yield "ma_post_upsert", edit_fn(
        ma_ref,
        "get_verified_user",
        MA_GUARD,
        "",
    ).replace(
        '    return tg_user["id"], tenant.db, tenant\n',
        MA_GUARD + '    return tg_user["id"], tenant.db, tenant\n',
        1,
    ), tg_ref, del_ref

    ma_defer_receipt_no_upsert = edit_fn(
        ma_ref,
        "get_verified_user",
        '            if _p5_order_is_composite(tenant.db, _p5_order):\n                raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported")',
        '            if _p5_order_is_composite(tenant.db, _p5_order):\n                return tg_user["id"], tenant.db, tenant',
    )
    yield "ma_after_photo_read", edit_fn(
        ma_defer_receipt_no_upsert,
        "api_order_receipt",
        "    photo_bytes = await photo.read()\n",
        '    photo_bytes = await photo.read()\n    if _p5_order_is_composite(db, order):\n        raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported")\n',
    ), tg_ref, del_ref

    yield "ma_after_send", edit_fn(
        ma_ref,
        "get_verified_user",
        '            if _p5_order_is_composite(tenant.db, _p5_order):\n                raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported")',
        '            if _p5_order_is_composite(tenant.db, _p5_order):\n                await send_photo_to_admins(tenant.db, tenant.bot_token, "unsafe", "{}", b"x", "receipt.jpg", "image/jpeg")\n                raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported")',
    ), tg_ref, del_ref

    yield "ma_wrong_reason", edit_fn(
        ma_ref,
        "get_verified_user",
        '            if _p5_order_is_composite(tenant.db, _p5_order):\n                raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported")',
        '            if _p5_order_is_composite(tenant.db, _p5_order):\n                raise HTTPException(403, "Unsupported order receipt")',
    ), tg_ref, del_ref

    yield "ma_leak_canary", edit_fn(
        ma_ref,
        "get_verified_user",
        '            if _p5_order_is_composite(tenant.db, _p5_order):\n                raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported")',
        '            if _p5_order_is_composite(tenant.db, _p5_order):\n                _p5_cp = tenant.db.get_custom_config_product(_p5_order["custom_product_id"]) if _p5_order["custom_product_id"] else None\n                raise HTTPException(403, "Composite Mini App checkout/receipt is unsupported: " + (_p5_cp["name"] if _p5_cp else ""))',
    ), tg_ref, del_ref

    yield "ma_custom_checks_products_collision", edit_fn(
        ma_ref,
        "_p5_order_is_composite",
        "            cp = db.get_custom_config_product(cpid)",
        "            cp = db.get_product(cpid)",
    ), tg_ref, del_ref

    yield "ma_foreign_owner_disclosure", edit_fn(
        ma_ref,
        "get_verified_user",
        '        if _p5_order is not None and _p5_order["user_id"] == tg_user["id"]:',
        "        if _p5_order is not None:",
    ), tg_ref, del_ref

    yield "ma_foreign_renewal_target_unowned", edit_fn(
        ma_ref,
        "_p5_order_is_composite",
        '            cc = db.get_custom_config_owned(tid, order["user_id"])',
        "            cc = db.get_custom_config_by_id(tid)",
    ), tg_ref, del_ref

    # --- Telegram receipt mutants (16) ---
    yield "tg_omit_fsm_guard", ma_ref, edit_fn(
        tg_ref, "receive_receipt", TG_FSM_GUARD, ""
    ), del_ref

    yield "tg_omit_fallback_guard", ma_ref, edit_fn(
        tg_ref, "reseller_request_receipt_catch", TG_FALLBACK_GUARD, ""
    ), del_ref

    yield "tg_omit_ordinary_product", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        '        if order["product_id"]:\n            prod = conn.execute("SELECT * FROM products WHERE id=?", (order["product_id"],)).fetchone()\n            if _p5_tg_is_comp_rec(prod):\n                return True',
        '        if order["product_id"]:\n            pass',
    ), del_ref

    yield "tg_omit_custom_product", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        '                cp = conn.execute("SELECT * FROM custom_config_products WHERE id=?", (cpid,)).fetchone()\n                if _p5_tg_is_comp_rec(cp):\n                    return True',
        "                pass",
    ), del_ref

    yield "tg_omit_renewal_custom_product", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        '                        else:\n                            cp = conn.execute("SELECT * FROM custom_config_products WHERE id=?", (cc_pid,)).fetchone()\n                            if _p5_tg_is_comp_rec(cp):\n                                return True',
        "                        else:\n                            pass",
    ), del_ref

    yield "tg_omit_renewal_test_plan", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        '                        if cc_src == "test":\n                            tp = conn.execute("SELECT * FROM test_config_plans WHERE id=?", (cc_pid,)).fetchone()\n                            if _p5_tg_is_comp_rec(tp):\n                                return True',
        '                        if cc_src == "test":\n                            pass',
    ), del_ref

    yield "tg_omit_renewal_custom_row", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        "                if cc is not None:\n                    if _p5_tg_is_comp_rec(cc):\n                        return True",
        "                if cc is not None:\n                    if False:\n                        return True",
    ), del_ref

    yield "tg_omit_renewal_bank_product", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        '                    if cfg["product_id"]:\n                        prod = conn.execute("SELECT * FROM products WHERE id=?", (cfg["product_id"],)).fetchone()\n                        if _p5_tg_is_comp_rec(prod):\n                            return True',
        '                    if cfg["product_id"]:\n                        pass',
    ), del_ref

    yield "tg_omit_renewal_bank_row", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        "                if cfg is not None:\n                    if _p5_tg_is_comp_rec(cfg):\n                        return True",
        "                if cfg is not None:\n                    if False:\n                        return True",
    ), del_ref

    tg_fsm_no_guard = edit_fn(tg_ref, "receive_receipt", TG_FSM_GUARD, "")
    yield "tg_fsm_after_persist", ma_ref, edit_fn(
        tg_fsm_no_guard,
        "receive_receipt",
        "        (await asyncio.to_thread(db.set_order_receipt, order_id, file_id, receipt_type))\n",
        "        (await asyncio.to_thread(db.set_order_receipt, order_id, file_id, receipt_type))\n" + TG_FSM_GUARD,
    ), del_ref

    tg_fb_no_guard = edit_fn(tg_ref, "reseller_request_receipt_catch", TG_FALLBACK_GUARD, "")
    yield "tg_fallback_swallowed_to_topup", ma_ref, edit_fn(
        tg_fb_no_guard,
        "reseller_request_receipt_catch",
        "            order = (await asyncio.to_thread(db.get_latest_pending_order_awaiting_receipt, message.from_user.id))\n",
        '            order = (await asyncio.to_thread(db.get_latest_pending_order_awaiting_receipt, message.from_user.id))\n            if order and await asyncio.to_thread(_p5_tg_order_is_composite, db, order):\n                raise ValueError("composite_unsupported")\n',
    ), del_ref

    yield "tg_fallback_inside_error_try", ma_ref, edit_fn(
        tg_fb_no_guard,
        "reseller_request_receipt_catch",
        '        if order:\n            try:\n',
        '        if order:\n            try:\n                if await asyncio.to_thread(_p5_tg_order_is_composite, db, order):\n                    raise ValueError("composite_unsupported")\n',
    ), del_ref

    yield "tg_wrong_reason", ma_ref, edit_fn(
        tg_ref,
        "receive_receipt",
        'raise ValueError("composite_unsupported")',
        'raise ValueError("unsupported_order")',
    ), del_ref

    yield "tg_custom_checks_products_collision", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        '                cp = conn.execute("SELECT * FROM custom_config_products WHERE id=?", (cpid,)).fetchone()',
        '                cp = conn.execute("SELECT * FROM products WHERE id=?", (cpid,)).fetchone()',
    ), del_ref

    yield "tg_renewal_test_checks_ccp_collision", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        '                            tp = conn.execute("SELECT * FROM test_config_plans WHERE id=?", (cc_pid,)).fetchone()',
        '                            tp = conn.execute("SELECT * FROM custom_config_products WHERE id=?", (cc_pid,)).fetchone()',
    ), del_ref

    yield "tg_foreign_renewal_target_unowned", ma_ref, edit_fn(
        tg_ref,
        "_p5_tg_order_is_composite",
        '                cc = conn.execute(\n                    "SELECT * FROM custom_configs WHERE id=? AND user_id=?",\n                    (tid, order["user_id"]),\n                ).fetchone()',
        '                cc = conn.execute(\n                    "SELECT * FROM custom_configs WHERE id=?",\n                    (tid,),\n                ).fetchone()',
    ), del_ref

    # --- config_delivery.py mutants (12) ---
    yield "del_omit_ordinary_product", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        '    if order["product_id"]:\n        prod = db.get_product(order["product_id"])\n        if _p5_del_is_comp_rec(prod):\n            return True',
        '    if order["product_id"]:\n        pass',
    )

    yield "del_omit_custom_product", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        "            cp = db.get_custom_config_product(cpid)\n            if _p5_del_is_comp_rec(cp):\n                return True",
        "            pass",
    )

    yield "del_omit_renewal_custom_product", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        "                    else:\n                        cp = db.get_custom_config_product(cc_pid)\n                        if _p5_del_is_comp_rec(cp):\n                            return True",
        "                    else:\n                        pass",
    )

    yield "del_omit_renewal_test_plan", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        '                    if cc_src == "test":\n                        tp = db.get_test_config_plan(cc_pid)',
        '                    if cc_src == "test":\n                        tp = db.get_custom_config_product(cc_pid)',
    )

    yield "del_omit_renewal_custom_row", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        "            if cc is not None:\n                if _p5_del_is_comp_rec(cc):\n                    return True",
        "            if cc is not None:\n                if False:\n                    return True",
    )

    yield "del_omit_renewal_bank_product", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        '                if cfg["product_id"]:\n                    prod = db.get_product(cfg["product_id"])\n                    if _p5_del_is_comp_rec(prod):\n                        return True',
        '                if cfg["product_id"]:\n                    pass',
    )

    yield "del_omit_renewal_bank_row", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        '            if cfg is not None and cfg["assigned_user_id"] == order["user_id"]:\n                if _p5_del_is_comp_rec(cfg):\n                    return True',
        '            if cfg is not None and cfg["assigned_user_id"] == order["user_id"]:\n                if False:\n                    return True',
    )

    del_no_guard = edit_fn(del_ref, "deliver_config_to_user", DEL_GUARD, "")
    indented_del = "\n".join(("    " + ln if ln else ln) for ln in DEL_GUARD.splitlines()) + "\n"
    yield "del_after_qr_and_photo", ma_ref, tg_ref, edit_fn(
        del_no_guard,
        "deliver_config_to_user",
        "        if sub_link_on:\n",
        indented_del + "        if sub_link_on:\n",
    )

    yield "del_wrong_reason", ma_ref, tg_ref, edit_fn(
        del_ref,
        "deliver_config_to_user",
        'raise ValueError("Composite records cannot use legacy delivery")',
        'raise ValueError("Unsupported delivery")',
    )

    yield "del_leak_secret", ma_ref, tg_ref, edit_fn(
        del_ref,
        "deliver_config_to_user",
        'raise ValueError("Composite records cannot use legacy delivery")',
        'raise ValueError(f"Composite records cannot use legacy delivery: {product_name}")',
    )

    yield "del_custom_checks_products_collision", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        "            cp = db.get_custom_config_product(cpid)",
        "            cp = db.get_product(cpid)",
    )

    yield "del_foreign_renewal_target_unowned", ma_ref, tg_ref, edit_fn(
        del_ref,
        "_p5_del_order_is_composite",
        '            cc = db.get_custom_config_owned(tid, order["user_id"])',
        "            cc = db.get_custom_config_by_id(tid)",
    )
