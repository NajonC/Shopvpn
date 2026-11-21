"""Reproducible scratch-only GAP-01 reference and independent rule mutations."""
import ast

SOURCES = ["admin_panel/server.py", "database.py"]
FN = "api_adjust_reseller_product_inventory"
GUARD = """    if 'service_kind' in product.keys() and product['service_kind'] == 'composite':
        raise HTTPException(403, 'composite_unsupported')
"""


def edit(source, function, old, new):
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function]
    assert len(nodes) == 1, function
    n = nodes[0]
    lines = source.splitlines(keepends=True)
    body = "".join(lines[n.lineno - 1:n.end_lineno])
    assert body.count(old) == 1, (function, old, body.count(old))
    return "".join(lines[:n.lineno - 1]) + body.replace(old, new, 1) + "".join(lines[n.end_lineno:])


def variants(web, db):
    reference = edit(web, FN, "    try:\n", GUARD + "    try:\n")
    yield "reference", reference, db
    yield "missing_guard", edit(reference, FN, GUARD, ""), db
    yield "wrong_kind", edit(reference, FN, "== 'composite'", "== 'other'"), db
    yield "no_reason", edit(reference, FN, "'composite_unsupported'", "'unsupported'"), db
    for marker in ("missing", "legacy"):
        predicate = "'service_kind' not in product.keys()" if marker == "missing" else "'service_kind' in product.keys() and product['service_kind'] == 'legacy'"
        extra = "    if " + predicate + ":\n        raise HTTPException(403, 'composite_unsupported')\n"
        yield "overstrict_" + marker, edit(reference, FN, GUARD, extra + GUARD), db
    global_guard = "    if any('service_kind' in row.keys() and row['service_kind'] == 'composite' for row in (db.get_product(p['id']) for p in db.get_all_products())):\n        raise HTTPException(403, 'composite_unsupported')\n"
    yield "overstrict_unrelated", edit(reference, FN, GUARD, global_guard + GUARD), db
    no_guard = edit(reference, FN, GUARD, "")
    audit = '    db.log_admin_action(admin["id"], "reseller_product_inventory", f"نماینده {tg_id} | محصول {product_id} | {body.delta:+d}", "reseller", tg_id)\n'
    yield "late_credit", edit(no_guard, FN, audit, GUARD + audit), db
    yield "late_both", edit(no_guard, FN, '    return {"ok": True, "qty_remaining": qty}', GUARD + '    return {"ok": True, "qty_remaining": qty}'), db
    yield "early_audit", edit(reference, FN, GUARD, audit + GUARD), db
    reordered = edit(reference, FN, audit, "")
    yield "audit_before_credit", edit(reordered, FN, GUARD + "    try:\n", GUARD + audit + "    try:\n"), db
    for name, old, new in [
        ("wrong_product", "db.adjust_reseller_product_credit(tg_id, product_id,", "db.adjust_reseller_product_credit(tg_id, product_id + 1,"),
        ("wrong_reseller", "db.adjust_reseller_product_credit(tg_id, product_id,", "db.adjust_reseller_product_credit(tg_id + 1, product_id,"),
        ("wrong_delta", "product_id, body.delta,", "product_id, body.delta + 1,"),
        ("wrong_admin", 'admin_id=admin["id"]', "admin_id=1"),
        ("wrong_reason", "reason=body.reason", "reason='wrong'"),
        ("wrong_audit_action", '"reseller_product_inventory"', '"wrong"'),
        ("wrong_audit_target", '"reseller", tg_id)', '"reseller", tg_id + 1)'),
    ]:
        yield name, edit(reference, FN, old, new), db
    block = '''            conn.execute(
                "INSERT INTO reseller_credit_log (user_id, delta_gb, reason, admin_id) VALUES (?, ?, ?, ?)",
                (reseller_id, 0, reason or f"تنظیم موجودی محصول #{product_id}: {delta:+d}", admin_id),
            )
'''
    yield "missing_credit_log", reference, edit(db, "adjust_reseller_product_credit", block, "")
