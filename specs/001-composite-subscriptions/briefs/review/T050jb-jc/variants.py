"""Independent query mutations; each from the reviewed original function."""
import ast
SOURCES=['database.py']
def variants(source):
    tree=ast.parse(source);fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='get_latest_pending_order_awaiting_receipt')
    lines=source.splitlines(keepends=True);body=''.join(lines[fn.lineno-1:fn.end_lineno])
    source=reference(source)
    tree=ast.parse(source);fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='get_latest_pending_order_awaiting_receipt')
    lines=source.splitlines(keepends=True);body=''.join(lines[fn.lineno-1:fn.end_lineno])
    yield 'reference',source
    yield 'missing_association_guard',source.replace('if result is not None and "service_kind" in result.keys() and result["service_kind"] == "composite":','if False:')
    edits=[
        ('wrong_owner','(user_tg_id,),','(user_tg_id+1,),'),
        ('missing_pending',"AND status='pending' ",''),
        ('receipt_filter','AND receipt_file_id IS NULL ','AND 1=1 '),
        ('empty_receipt_allowed','receipt_file_id IS NULL',"(receipt_file_id IS NULL OR receipt_file_id='')"),
        ('crypto_allowed','AND NOT EXISTS','AND EXISTS'),
        ('invoice_kind',"ci.kind='order'", "ci.kind='wallet_topup'"),
        ('invoice_ref','ci.ref_id=orders.id','ci.ref_id=orders.id+100'),
        ('invoice_owner_filter',"ci.kind='order'", "ci.kind='order' AND ci.user_id=orders.user_id"),
        ('invoice_status_filter',"ci.kind='order'", "ci.kind='order' AND ci.status='completed'"),
        ('oldest','ORDER BY id DESC','ORDER BY id ASC'),
        ('creation_order','ORDER BY id DESC','ORDER BY created_at DESC'),
        ('overstrict','AND receipt_file_id IS NULL','AND final_price>1 AND receipt_file_id IS NULL'),
        ('return_none','return result','return None'),
        ('return_dict','return result','return {}'),
    ]
    for name,old,new in edits:
        assert body.count(old)==1,(name,body.count(old))
        changed=body.replace(old,new);mut=''.join(lines[:fn.lineno-1])+changed+''.join(lines[fn.end_lineno:])
        ast.parse(mut);yield name,mut
    changed=body.replace('        with self._get_conn() as conn:', '        with self._get_conn() as conn:\n            conn.execute("UPDATE users SET referral_credit=0")')
    assert changed!=body
    yield 'unexpected_write',''.join(lines[:fn.lineno-1])+changed+''.join(lines[fn.end_lineno:])
    split=body.index('        with self._get_conn() as conn:')
    changed=body[:split]+'        try:\n'+''.join('    '+line for line in body[split:].splitlines(keepends=True))+'\n        except Exception:\n            return None\n'
    yield 'swallowed_sql_fault',''.join(lines[:fn.lineno-1])+changed+''.join(lines[fn.end_lineno:])

def reference(source):
    tree=ast.parse(source);fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='get_latest_pending_order_awaiting_receipt')
    lines=source.splitlines(keepends=True);body=''.join(lines[fn.lineno-1:fn.end_lineno])
    body=body.replace('            return conn.execute(', '            result = conn.execute(')
    body+='\n            if result is not None and "service_kind" in result.keys() and result["service_kind"] == "composite":\n                raise ValueError("composite_unsupported")\n            return result\n'
    return ''.join(lines[:fn.lineno-1])+body+''.join(lines[fn.end_lineno:])
