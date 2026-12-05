"""T050-CG-P04 scratch-only executable reference and 34 independent rule-based mutants."""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

SOURCES = [
    "miniapp/server.py",
    "admin_panel/server.py",
]

PACKET = "tests/integration/test_composite_miniapp_gets_and_reverse_delete.py"
ROOT = Path(__file__).resolve().parent.parent

_t050i_spec = importlib.util.spec_from_file_location("t050i_verify", ROOT / "T050i/verify.py")
_t050i = importlib.util.module_from_spec(_t050i_spec)
_t050i_spec.loader.exec_module(_t050i)


def edit(source: str, fn: str, old: str, new: str) -> str:
    nodes = [
        n
        for n in ast.walk(ast.parse(source))
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == fn
    ]
    assert len(nodes) == 1, (fn, len(nodes))
    node = nodes[0]
    lines = source.splitlines(True)
    body = "".join(lines[node.lineno - 1 : node.end_lineno])
    assert body.count(old) == 1, (fn, old, body.count(old))
    return (
        "".join(lines[: node.lineno - 1])
        + body.replace(old, new, 1)
        + "".join(lines[node.end_lineno :])
    )


def webreplace(source: str, fn: str, old: str, new: str) -> str:
    a = source.index("def " + fn + "(")
    b = source.find("\n\n@app.", a)
    if b < 0:
        b = len(source)
    body = source[a:b]
    assert body.count(old) == 1, (fn, old, body.count(old))
    return source[:a] + body.replace(old, new, 1) + source[b:]


# ---------------------------------------------------------------------------
# Mini App unified reference blocks (pre-upsert in get_verified_user)
# ---------------------------------------------------------------------------

GW_BLOCK = """    if getattr(request.scope.get("endpoint"), "__name__", "") == "api_list_public_gateways":
        _gw_custom = str(request.query_params.get("custom_config", "")).lower() in ("1", "true", "yes")
        if not _gw_custom:
            try:
                _gw_pid = int(request.query_params.get("product_id", ""))
            except (ValueError, TypeError):
                _gw_pid = None
            if _gw_pid is not None:
                _gw_prod = tenant.db.get_product(_gw_pid)
                if _gw_prod is not None and "service_kind" in _gw_prod.keys() and _gw_prod["service_kind"] == "composite":
                    raise HTTPException(403, "composite_unsupported")
"""

MDEL_BLOCK = """    if getattr(request.scope.get("endpoint"), "__name__", "") == "api_delete_order_config":
        _del_cid = int(request.path_params["config_id"])
        _del_db = tenant.db
        _del_uid = tg_user["id"]
        _del_cfg = _del_db.get_config_by_id(_del_cid)
        _del_owned = _del_cfg is not None and _del_cfg["assigned_user_id"] == _del_uid
        if _del_owned:
            _del_records = [_del_cfg]
            if _del_cfg["product_id"]:
                _del_records.append(_del_db.get_product(_del_cfg["product_id"]))
            _del_orders = []
            if _del_cfg["order_id"]:
                _o = _del_db.get_order(_del_cfg["order_id"])
                if _o is not None:
                    _del_orders.append(_o)
            else:
                with _del_db._get_conn() as _conn:
                    _rev_ids = [
                        r["id"]
                        for r in _conn.execute(
                            "SELECT id FROM orders WHERE config_id=? AND user_id=?",
                            (_del_cid, _del_uid),
                        ).fetchall()
                    ]
                for _rid in _rev_ids:
                    _o = _del_db.get_order(_rid)
                    if _o is not None:
                        _del_orders.append(_o)
            for _o in _del_orders:
                _del_records.append(_o)
                if _o["product_id"]:
                    _del_records.append(_del_db.get_product(_o["product_id"]))
            if any(_r is not None and "service_kind" in _r.keys() and _r["service_kind"] == "composite" for _r in _del_records):
                raise HTTPException(403, "composite_unsupported")
"""

BANK_ORDERS_EXTRA = """        if operation == "api_orders":
            for _order in orders:
                if _order["is_custom_config"]:
                    _cpid = _order["custom_product_id"] if "custom_product_id" in _order.keys() else None
                    _cp = db.get_custom_config_product(_cpid) if _cpid else None
                    if _cp is not None:
                        records.append(_cp)
                else:
                    _bank = db.get_order_configs(_order["id"]) if _order["status"] == "approved" else []
                    if not _bank and _order["config_id"]:
                        _cfg = db.get_config_by_id(_order["config_id"])
                        _bank = [_cfg] if _cfg else []
                    records.extend(c for c in _bank if c["assigned_user_id"] == user_id)
"""

BANK_SUB_EXTRA = """        if operation == "api_sub_info":
            for _order in orders:
                _bank = db.get_order_configs(_order["id"]) if _order["status"] == "approved" else []
                if not _bank and _order["config_id"]:
                    _cfg = db.get_config_by_id(_order["config_id"])
                    _bank = [_cfg] if _cfg else []
                records.extend(c for c in _bank if c["assigned_user_id"] == user_id and c["link"] == link)
"""

BANK_EXPIRING_EXTRA = """        if operation == "api_expiring":
            for _erow in rows:
                if _erow["product_id"] is not None:
                    _ecfg = db.get_config_by_id(_erow["config_id"])
                    if _ecfg is not None:
                        records.append(_ecfg)
                        if _ecfg["product_id"]:
                            _ebprod = db.get_product(_ecfg["product_id"])
                            if _ebprod is not None:
                                records.append(_ebprod)
"""

CUSTOM_EXTRA = """        if operation in {"api_custom_configs", "api_sub_info", "api_expiring", "api_custom_config_history"}:
            for _custom in customs:
                _pid = _custom["product_id"] if "product_id" in _custom.keys() else None
                _cp = db.get_custom_config_product(_pid) if _pid is not None else None
                if _cp is not None:
                    records.append(_cp)
"""

RETRIEVAL_GUARD = _t050i.GUARD.replace(
    '        if operation == "api_orders":\n            orders = list(db.get_user_orders(user_id))\n',
    '        if operation == "api_orders":\n            orders = [o for o in db.get_user_orders(user_id) if not o["is_renewal"]]\n',
).replace(
    "        for record in records:\n",
    BANK_ORDERS_EXTRA + BANK_SUB_EXTRA + BANK_EXPIRING_EXTRA + CUSTOM_EXTRA + "        for record in records:\n",
)

# ---------------------------------------------------------------------------
# Admin panel reference helper (reverse orders.config_id + bank product)
# ---------------------------------------------------------------------------

ADMIN_HELPER = """def _p4_composite(row):
    return row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite"


def _p4_bank_admit(config_id):
    row = db.get_config_by_id(config_id)
    if row is None:
        return
    records = [row]
    if row["product_id"]:
        records.append(db.get_product(row["product_id"]))
    orders = []
    if row["order_id"]:
        o = db.get_order(row["order_id"])
        if o is not None:
            orders.append(o)
    else:
        with db._get_conn() as conn:
            if row["assigned_user_id"]:
                rev_rows = conn.execute(
                    "SELECT id FROM orders WHERE config_id=? AND user_id=?",
                    (config_id, row["assigned_user_id"]),
                ).fetchall()
            else:
                rev_rows = conn.execute(
                    "SELECT id FROM orders WHERE config_id=?",
                    (config_id,),
                ).fetchall()
        for rr in rev_rows:
            o = db.get_order(rr["id"])
            if o is not None:
                orders.append(o)
    for o in orders:
        records.append(o)
        if o["product_id"]:
            records.append(db.get_product(o["product_id"]))
    if any(_p4_composite(r) for r in records):
        raise HTTPException(403, "composite_unsupported")


"""

U_ANCHOR = '    tg_user = result["user"]\n'
RET_ANCHOR = '    return tg_user["id"], tenant.db, tenant\n'


def _build_reference(mini_s: str, admin_s: str):
    sig = "def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):"
    mini_ref = edit(
        mini_s,
        "get_verified_user",
        sig,
        "async def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):",
    )
    mini_ref = edit(
        mini_ref,
        "get_verified_user",
        U_ANCHOR,
        U_ANCHOR + GW_BLOCK + MDEL_BLOCK + RETRIEVAL_GUARD,
    )

    admin_ref = admin_s.replace(
        '@app.delete("/api/user-configs/{config_id}")\ndef api_user_config_delete(',
        ADMIN_HELPER + '@app.delete("/api/user-configs/{config_id}")\ndef api_user_config_delete(',
        1,
    )
    admin_ref = webreplace(
        admin_ref,
        "api_user_config_delete",
        "    row = db.admin_delete_bank_config(config_id)",
        "    _p4_bank_admit(config_id)\n    row = db.admin_delete_bank_config(config_id)",
    )
    admin_ref = webreplace(
        admin_ref,
        "api_delete_config",
        "    db.delete_config(config_id)",
        "    _p4_bank_admit(config_id)\n    db.delete_config(config_id)",
    )
    return mini_ref, admin_ref


EXPECT = {
    # --- P4-1: api_list_public_gateways (7 mutants) ---
    "gw_omit_guard": [
        (f"{PACKET}::test_api_list_public_gateways_explicit_product_id_composite_refused[product_id_only]", "executed auth upsert"),
        (f"{PACKET}::test_api_list_public_gateways_explicit_product_id_composite_refused[product_id_with_amount]", "executed auth upsert"),
    ],
    "gw_post_upsert": [
        (f"{PACKET}::test_api_list_public_gateways_explicit_product_id_composite_refused[product_id_only]", "executed auth upsert"),
    ],
    "gw_after_force_join": [
        (f"{PACKET}::test_api_list_public_gateways_explicit_product_id_composite_refused[product_id_only]", "force-join membership check"),
    ],
    "gw_wrong_reason": [
        (f"{PACKET}::test_api_list_public_gateways_explicit_product_id_composite_refused[product_id_only]", "must refuse composite product_id"),
    ],
    "gw_leak_product_name": [
        (f"{PACKET}::test_api_list_public_gateways_explicit_product_id_composite_refused[product_id_only]", "SECRET-P4-GW-PROD"),
    ],
    "gw_overstrict_plain_or_legacy": [
        (f"{PACKET}::test_api_list_public_gateways_controls_and_nondisclosure[plain_directory_with_composite_in_catalog]", "permitted api_list_public_gateways failed"),
        (f"{PACKET}::test_api_list_public_gateways_controls_and_nondisclosure[ordinary_legacy_product_id]", "permitted api_list_public_gateways failed"),
    ],
    "gw_overstrict_premigration_and_custom": [
        (f"{PACKET}::test_api_list_public_gateways_controls_and_nondisclosure[premigration_explicit_product_id]", "permitted api_list_public_gateways failed"),
        (f"{PACKET}::test_api_list_public_gateways_controls_and_nondisclosure[custom_config_flag_without_product_id]", "permitted api_list_public_gateways failed"),
    ],
    # --- P4-2: api_orders (7 mutants) ---
    "orders_omit_custom_product_check": [
        (f"{PACKET}::test_api_orders_pending_custom_product_composite_refused[pending_custom_only]", "executed auth upsert"),
        (f"{PACKET}::test_api_orders_pending_custom_product_composite_refused[mixed_pending_custom_and_legacy_bank]", "executed auth upsert"),
    ],
    "orders_custom_product_post_upsert": [
        (f"{PACKET}::test_api_orders_pending_custom_product_composite_refused[pending_custom_only]", "executed auth upsert"),
    ],
    "orders_wrong_namespace_products": [
        (f"{PACKET}::test_api_orders_omitted_renewal_and_custom_product_controls[pending_custom_order_numeric_product_collision_legacy]", "permitted api_orders failed"),
    ],
    "orders_include_omitted_renewals": [
        (f"{PACKET}::test_api_orders_omitted_renewal_and_custom_product_controls[omitted_composite_renewal_allows_ordinary_listing]", "permitted api_orders failed"),
        (f"{PACKET}::test_api_orders_omitted_renewal_and_custom_product_controls[omitted_composite_renewal_product_allows_ordinary_listing]", "permitted api_orders failed"),
    ],
    "orders_wrong_reason": [
        (f"{PACKET}::test_api_orders_pending_custom_product_composite_refused[pending_custom_only]", "must refuse pending custom order"),
    ],
    "orders_leak_custom_name": [
        (f"{PACKET}::test_api_orders_pending_custom_product_composite_refused[pending_custom_only]", "SECRET-P4-CCP"),
    ],
    "orders_overstrict_premigration": [
        (f"{PACKET}::test_api_orders_omitted_renewal_and_custom_product_controls[premigration_pending_custom_order]", "permitted api_orders failed"),
    ],
    # --- P4-3: api_expiring (7 mutants) ---
    "expiring_omit_bank_lookup": [
        (f"{PACKET}::test_api_expiring_bank_row_resolution_composite_refused[bank_product_forward_link_ordinary_order]", "executed auth upsert"),
        (f"{PACKET}::test_api_expiring_bank_row_resolution_composite_refused[bank_product_reverse_link_ordinary_order]", "executed auth upsert"),
        (f"{PACKET}::test_api_expiring_bank_row_resolution_composite_refused[bank_row_direct_marker_ordinary_parents]", "executed auth upsert"),
    ],
    "expiring_omit_bank_product": [
        (f"{PACKET}::test_api_expiring_bank_row_resolution_composite_refused[bank_product_forward_link_ordinary_order]", "executed auth upsert"),
        (f"{PACKET}::test_api_expiring_bank_row_resolution_composite_refused[bank_product_reverse_link_ordinary_order]", "executed auth upsert"),
    ],
    "expiring_omit_bank_direct_row": [
        (f"{PACKET}::test_api_expiring_bank_row_resolution_composite_refused[bank_row_direct_marker_ordinary_parents]", "executed auth upsert"),
    ],
    "expiring_bank_post_upsert": [
        (f"{PACKET}::test_api_expiring_bank_row_resolution_composite_refused[bank_product_forward_link_ordinary_order]", "executed auth upsert"),
    ],
    "expiring_bank_after_fetch": [
        (f"{PACKET}::test_api_expiring_bank_row_resolution_composite_refused[bank_product_forward_link_ordinary_order]", "fetch_sub_info before composite refusal"),
    ],
    "expiring_wrong_id_namespace_on_custom": [
        (f"{PACKET}::test_api_expiring_bank_controls[legacy_due_custom_numeric_id_collision_with_composite_bank]", "permitted api_expiring failed"),
    ],
    "expiring_overstrict_all_user_configs_and_premig": [
        (f"{PACKET}::test_api_expiring_bank_controls[legacy_due_bank_with_far_and_foreign_composite_bank]", "permitted api_expiring failed"),
        (f"{PACKET}::test_api_expiring_bank_controls[premigration_due_bank]", "permitted api_expiring failed"),
    ],
    # --- P4-4: miniapp api_delete_order_config (7 mutants) ---
    "mdel_omit_bank_product": [
        (f"{PACKET}::test_miniapp_bank_delete_reverse_order_and_bank_product_refused[null_order_id_bank_product_marked]", "executed auth upsert"),
    ],
    "mdel_omit_reverse_order": [
        (f"{PACKET}::test_miniapp_bank_delete_reverse_order_and_bank_product_refused[null_order_id_reverse_order_marked]", "executed auth upsert"),
        (f"{PACKET}::test_miniapp_bank_delete_reverse_order_and_bank_product_refused[null_order_id_reverse_order_product_marked]", "executed auth upsert"),
    ],
    "mdel_omit_reverse_order_product": [
        (f"{PACKET}::test_miniapp_bank_delete_reverse_order_and_bank_product_refused[null_order_id_reverse_order_product_marked]", "executed auth upsert"),
    ],
    "mdel_post_upsert": [
        (f"{PACKET}::test_miniapp_bank_delete_reverse_order_and_bank_product_refused[null_order_id_reverse_order_marked]", "executed auth upsert"),
    ],
    "mdel_after_delete": [
        (f"{PACKET}::test_miniapp_bank_delete_reverse_order_and_bank_product_refused[null_order_id_reverse_order_marked]", "executed auth upsert"),
    ],
    "mdel_foreign_disclosure": [
        (f"{PACKET}::test_miniapp_bank_delete_reverse_controls_and_nondisclosure[foreign_owner_reverse_composite_no_disclosure]", "403 == 404"),
    ],
    "mdel_overstrict_sibling_and_premig": [
        (f"{PACKET}::test_miniapp_bank_delete_reverse_controls_and_nondisclosure[legacy_null_order_id_reverse_with_composite_sibling]", "permitted api_delete_order_config failed"),
        (f"{PACKET}::test_miniapp_bank_delete_reverse_controls_and_nondisclosure[premigration_null_order_id_reverse]", "permitted api_delete_order_config failed"),
    ],
    # --- P4-5: admin api_user_config_delete (6 mutants) ---
    "adel_omit_reverse_order": [
        (f"{PACKET}::test_admin_user_config_delete_reverse_order_and_bank_product_refused[admin_null_order_id_reverse_order_marked]", "reached admin_delete_bank_config"),
        (f"{PACKET}::test_admin_user_config_delete_reverse_order_and_bank_product_refused[admin_null_order_id_reverse_order_product_marked]", "reached admin_delete_bank_config"),
    ],
    "adel_omit_reverse_order_product": [
        (f"{PACKET}::test_admin_user_config_delete_reverse_order_and_bank_product_refused[admin_null_order_id_reverse_order_product_marked]", "reached admin_delete_bank_config"),
    ],
    "adel_omit_bank_product": [
        (f"{PACKET}::test_admin_user_config_delete_reverse_order_and_bank_product_refused[admin_null_order_id_bank_product_marked]", "reached admin_delete_bank_config"),
    ],
    "adel_late_after_delete": [
        (f"{PACKET}::test_admin_user_config_delete_reverse_order_and_bank_product_refused[admin_null_order_id_reverse_order_marked]", "reached admin_delete_bank_config"),
    ],
    "adel_wrong_reason": [
        (f"{PACKET}::test_admin_user_config_delete_reverse_order_and_bank_product_refused[admin_null_order_id_reverse_order_marked]", "must refuse composite reverse/product bank row"),
    ],
    "adel_overstrict_custom_collision_and_premig": [
        (f"{PACKET}::test_admin_user_config_delete_reverse_controls[admin_legacy_reverse_order_with_composite_sibling_and_custom_collision]", "permitted api_user_config_delete failed"),
        (f"{PACKET}::test_admin_user_config_delete_reverse_controls[admin_premigration_reverse_order]", "permitted api_user_config_delete failed"),
    ],
}


def variants(mini_s: str, admin_s: str):
    mini_ref, admin_ref = _build_reference(mini_s, admin_s)
    yield "reference", mini_ref, admin_ref

    # --- P4-1: api_list_public_gateways (7 mutants) ---
    yield "gw_omit_guard", edit(mini_ref, "get_verified_user", GW_BLOCK, ""), admin_ref
    gw_post = edit(mini_ref, "get_verified_user", GW_BLOCK, "")
    gw_post = edit(gw_post, "get_verified_user", RET_ANCHOR, GW_BLOCK + RET_ANCHOR)
    yield "gw_post_upsert", gw_post, admin_ref
    gw_late = edit(
        mini_ref,
        "get_verified_user",
        '                    raise HTTPException(403, "composite_unsupported")\n',
        '                    await _force_join_check(tg_user["id"], tenant.db, tenant)\n'
        '                    raise HTTPException(403, "composite_unsupported")\n',
    )
    yield "gw_after_force_join", gw_late, admin_ref
    yield "gw_wrong_reason", edit(
        mini_ref, "get_verified_user", GW_BLOCK, GW_BLOCK.replace('"composite_unsupported"', '"unsupported"')
    ), admin_ref
    yield "gw_leak_product_name", edit(
        mini_ref,
        "get_verified_user",
        GW_BLOCK,
        GW_BLOCK.replace(
            'raise HTTPException(403, "composite_unsupported")',
            'raise HTTPException(403, f"composite_unsupported: {_gw_prod[\'name\']}")',
        ),
    ), admin_ref
    yield "gw_overstrict_plain_or_legacy", edit(
        mini_ref,
        "get_verified_user",
        GW_BLOCK,
        '    if getattr(request.scope.get("endpoint"), "__name__", "") == "api_list_public_gateways":\n'
        '        if any("service_kind" in p.keys() and p["service_kind"] == "composite" for p in tenant.db.get_all_products()):\n'
        '            raise HTTPException(403, "composite_unsupported")\n',
    ), admin_ref
    yield "gw_overstrict_premigration_and_custom", edit(
        mini_ref,
        "get_verified_user",
        GW_BLOCK,
        '    if getattr(request.scope.get("endpoint"), "__name__", "") == "api_list_public_gateways":\n'
        '        _gw_custom = str(request.query_params.get("custom_config", "")).lower() in ("1", "true", "yes")\n'
        '        if _gw_custom:\n'
        '            raise HTTPException(403, "composite_unsupported")\n'
        '        try:\n'
        '            _gw_pid = int(request.query_params.get("product_id", ""))\n'
        '        except (ValueError, TypeError):\n'
        '            _gw_pid = None\n'
        '        if _gw_pid is not None:\n'
        '            _gw_prod = tenant.db.get_product(_gw_pid)\n'
        '            if _gw_prod is not None and ("service_kind" not in _gw_prod.keys() or _gw_prod["service_kind"] == "composite"):\n'
        '                raise HTTPException(403, "composite_unsupported")\n',
    ), admin_ref

    # --- P4-2: api_orders (7 mutants) ---
    yield "orders_omit_custom_product_check", edit(
        mini_ref,
        "get_verified_user",
        '                if _order["is_custom_config"]:\n'
        '                    _cpid = _order["custom_product_id"] if "custom_product_id" in _order.keys() else None\n'
        '                    _cp = db.get_custom_config_product(_cpid) if _cpid else None\n'
        '                    if _cp is not None:\n'
        '                        records.append(_cp)\n',
        '                if _order["is_custom_config"]:\n                    pass\n',
    ), admin_ref
    assert RETRIEVAL_GUARD.count("'api_orders',") == 1
    orders_post = edit(
        mini_ref,
        "get_verified_user",
        RETRIEVAL_GUARD,
        RETRIEVAL_GUARD.replace("'api_orders',", "'__disabled_orders__',", 1),
    )
    orders_post = edit(
        orders_post,
        "get_verified_user",
        RET_ANCHOR,
        RETRIEVAL_GUARD + RET_ANCHOR,
    )
    yield "orders_custom_product_post_upsert", orders_post, admin_ref
    yield "orders_wrong_namespace_products", edit(
        mini_ref,
        "get_verified_user",
        '_cp = db.get_custom_config_product(_cpid) if _cpid else None',
        '_cp = db.get_product(_cpid) if _cpid else None',
    ), admin_ref
    yield "orders_include_omitted_renewals", edit(
        mini_ref,
        "get_verified_user",
        'orders = [o for o in db.get_user_orders(user_id) if not o["is_renewal"]]',
        'orders = list(db.get_user_orders(user_id))',
    ), admin_ref
    yield "orders_wrong_reason", edit(
        mini_ref,
        "get_verified_user",
        f'raise HTTPException(403, "{_t050i.REASON}")',
        'raise HTTPException(403, "Unsupported retrieval")',
    ), admin_ref
    yield "orders_leak_custom_name", edit(
        mini_ref,
        "get_verified_user",
        f'raise HTTPException(403, "{_t050i.REASON}")',
        'raise HTTPException(403, f"Composite unsupported: {record[\'name\'] if \'name\' in record.keys() else \'\'}")',
    ), admin_ref
    yield "orders_overstrict_premigration", edit(
        mini_ref,
        "get_verified_user",
        'if "service_kind" in record.keys() and record["service_kind"] == "composite":',
        'if ("service_kind" in record.keys() and record["service_kind"] == "composite") or (operation == "api_orders" and "service_kind" not in record.keys()):',
    ), admin_ref

    # --- P4-3: api_expiring (7 mutants) ---
    yield "expiring_omit_bank_lookup", edit(mini_ref, "get_verified_user", BANK_EXPIRING_EXTRA, ""), admin_ref
    yield "expiring_omit_bank_product", edit(
        mini_ref,
        "get_verified_user",
        '                        if _ecfg["product_id"]:\n'
        '                            _ebprod = db.get_product(_ecfg["product_id"])\n'
        '                            if _ebprod is not None:\n'
        '                                records.append(_ebprod)\n',
        "                        pass\n",
    ), admin_ref
    yield "expiring_omit_bank_direct_row", edit(
        mini_ref,
        "get_verified_user",
        "                        records.append(_ecfg)\n",
        "                        pass\n",
    ), admin_ref
    assert RETRIEVAL_GUARD.count("'api_expiring',") == 1
    exp_post = edit(
        mini_ref,
        "get_verified_user",
        RETRIEVAL_GUARD,
        RETRIEVAL_GUARD.replace("'api_expiring',", "'__disabled_expiring__',", 1),
    )
    exp_post = edit(exp_post, "get_verified_user", RET_ANCHOR, RETRIEVAL_GUARD + RET_ANCHOR)
    yield "expiring_bank_post_upsert", exp_post, admin_ref
    yield "expiring_bank_after_fetch", edit(
        mini_ref,
        "get_verified_user",
        "        for record in records:\n",
        '        if operation == "api_expiring":\n'
        '            for _er in rows:\n'
        '                await fetch_sub_info(_er["link"])\n'
        "        for record in records:\n",
    ), admin_ref
    yield "expiring_wrong_id_namespace_on_custom", edit(
        mini_ref,
        "get_verified_user",
        '                if _erow["product_id"] is not None:\n',
        "                if True:\n",
    ), admin_ref
    yield "expiring_overstrict_all_user_configs_and_premig", edit(
        mini_ref,
        "get_verified_user",
        BANK_EXPIRING_EXTRA,
        BANK_EXPIRING_EXTRA
        + '        if operation == "api_expiring":\n'
        + '            for _o in all_orders:\n'
        + '                records.append(_o)\n'
        + '                if _o["product_id"]:\n'
        + '                    _op = db.get_product(_o["product_id"])\n'
        + '                    if _op is not None:\n'
        + '                        records.append(_op)\n'
        + '            if any("service_kind" not in r.keys() for r in all_orders):\n'
        + '                raise HTTPException(403, "Composite unsupported")\n',
    ), admin_ref

    # --- P4-4: miniapp api_delete_order_config (7 mutants) ---
    yield "mdel_omit_bank_product", edit(
        mini_ref,
        "get_verified_user",
        '            if _del_cfg["product_id"]:\n'
        '                _del_records.append(_del_db.get_product(_del_cfg["product_id"]))\n',
        "            pass\n",
    ), admin_ref
    yield "mdel_omit_reverse_order", edit(
        mini_ref,
        "get_verified_user",
        '            else:\n'
        '                with _del_db._get_conn() as _conn:\n'
        '                    _rev_ids = [\n'
        '                        r["id"]\n'
        '                        for r in _conn.execute(\n'
        '                            "SELECT id FROM orders WHERE config_id=? AND user_id=?",\n'
        '                            (_del_cid, _del_uid),\n'
        '                        ).fetchall()\n'
        '                    ]\n'
        '                for _rid in _rev_ids:\n'
        '                    _o = _del_db.get_order(_rid)\n'
        '                    if _o is not None:\n'
        '                        _del_orders.append(_o)\n',
        "",
    ), admin_ref
    yield "mdel_omit_reverse_order_product", edit(
        mini_ref,
        "get_verified_user",
        '            for _o in _del_orders:\n'
        '                _del_records.append(_o)\n'
        '                if _o["product_id"]:\n'
        '                    _del_records.append(_del_db.get_product(_o["product_id"]))\n',
        '            for _o in _del_orders:\n'
        '                _del_records.append(_o)\n',
    ), admin_ref
    mdel_post = edit(mini_ref, "get_verified_user", MDEL_BLOCK, "")
    mdel_post = edit(mdel_post, "get_verified_user", RET_ANCHOR, MDEL_BLOCK + RET_ANCHOR)
    yield "mdel_post_upsert", mdel_post, admin_ref
    mdel_after = edit(mini_ref, "get_verified_user", MDEL_BLOCK, "")
    mdel_after = edit(
        mdel_after,
        "api_delete_order_config",
        "    removed = db.delete_owned_config(config_id, tg_id)\n",
        "    removed = db.delete_owned_config(config_id, tg_id)\n"
        '    if removed is not None:\n'
        '        raise HTTPException(403, "composite_unsupported")\n',
    )
    yield "mdel_after_delete", mdel_after, admin_ref
    yield "mdel_foreign_disclosure", edit(
        mini_ref,
        "get_verified_user",
        '        _del_owned = _del_cfg is not None and _del_cfg["assigned_user_id"] == _del_uid\n',
        '        _del_owned = _del_cfg is not None\n        _del_uid = _del_cfg["assigned_user_id"] if _del_cfg is not None else _del_uid\n',
    ), admin_ref
    yield "mdel_overstrict_sibling_and_premig", edit(
        mini_ref,
        "get_verified_user",
        '            if any(_r is not None and "service_kind" in _r.keys() and _r["service_kind"] == "composite" for _r in _del_records):\n',
        '            if any(_r is not None and ("service_kind" not in _r.keys() or _r["service_kind"] == "composite") for _r in _del_orders) or any("service_kind" in o.keys() and o["service_kind"] == "composite" for o in _del_db.get_user_orders(_del_uid)):\n',
    ), admin_ref

    # --- P4-5: admin api_user_config_delete (6 mutants) ---
    yield "adel_omit_reverse_order", mini_ref, edit(
        admin_ref,
        "_p4_bank_admit",
        '    else:\n'
        '        with db._get_conn() as conn:\n'
        '            if row["assigned_user_id"]:\n'
        '                rev_rows = conn.execute(\n'
        '                    "SELECT id FROM orders WHERE config_id=? AND user_id=?",\n'
        '                    (config_id, row["assigned_user_id"]),\n'
        '                ).fetchall()\n'
        '            else:\n'
        '                rev_rows = conn.execute(\n'
        '                    "SELECT id FROM orders WHERE config_id=?",\n'
        '                    (config_id,),\n'
        '                ).fetchall()\n'
        '        for rr in rev_rows:\n'
        '            o = db.get_order(rr["id"])\n'
        '            if o is not None:\n'
        '                orders.append(o)\n',
        "",
    )
    yield "adel_omit_reverse_order_product", mini_ref, edit(
        admin_ref,
        "_p4_bank_admit",
        '    for o in orders:\n'
        '        records.append(o)\n'
        '        if o["product_id"]:\n'
        '            records.append(db.get_product(o["product_id"]))\n',
        '    for o in orders:\n'
        '        records.append(o)\n',
    )
    yield "adel_omit_bank_product", mini_ref, edit(
        admin_ref,
        "_p4_bank_admit",
        '    if row["product_id"]:\n'
        '        records.append(db.get_product(row["product_id"]))\n',
        "",
    )
    adel_late = webreplace(
        admin_ref,
        "api_user_config_delete",
        "    _p4_bank_admit(config_id)\n    row = db.admin_delete_bank_config(config_id)",
        "    row = db.admin_delete_bank_config(config_id)\n    if row is not None:\n        raise HTTPException(403, 'composite_unsupported')",
    )
    yield "adel_late_after_delete", mini_ref, adel_late
    yield "adel_wrong_reason", mini_ref, edit(
        admin_ref,
        "_p4_bank_admit",
        'raise HTTPException(403, "composite_unsupported")',
        'raise HTTPException(403, "unsupported")',
    )
    yield "adel_overstrict_custom_collision_and_premig", mini_ref, edit(
        admin_ref,
        "_p4_bank_admit",
        '    if any(_p4_composite(r) for r in records):\n',
        '    _cc = db.get_custom_config_by_id(config_id)\n'
        '    if _cc is not None and _cc["order_id"]:\n'
        '        records.append(db.get_order(_cc["order_id"]))\n'
        '    if any(_p4_composite(r) for r in records) or any(o is not None and "service_kind" not in o.keys() for o in orders):\n',
    )
