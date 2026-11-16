"""Independent query mutations; each from the reviewed original function."""
import ast
SOURCES=['database.py']
def variants(source):
    tree=ast.parse(source);fn=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='get_latest_pending_topup_awaiting_receipt')
    lines=source.splitlines(keepends=True);body=''.join(lines[fn.lineno-1:fn.end_lineno])
    yield 'reference',source
    edits=[
        ('wrong_owner','(user_tg_id,),','(user_tg_id+1,),'),
        ('missing_pending',"AND status='pending' ",''),
        ('receipt_filter','AND receipt_file_id IS NULL ','AND 1=1 '),
        ('empty_receipt_allowed','receipt_file_id IS NULL',"(receipt_file_id IS NULL OR receipt_file_id='')"),
        ('crypto_allowed','AND NOT EXISTS','AND EXISTS'),
        ('invoice_kind',"ci.kind='wallet_topup'", "ci.kind='order'"),
        ('invoice_ref','ci.ref_id=wallet_topups.id','ci.ref_id=wallet_topups.id+100'),
        ('invoice_owner_filter',"ci.kind='wallet_topup'", "ci.kind='wallet_topup' AND ci.user_id=wallet_topups.user_id"),
        ('invoice_status_filter',"ci.kind='wallet_topup'", "ci.kind='wallet_topup' AND ci.status='completed'"),
        ('oldest','ORDER BY id DESC','ORDER BY id ASC'),
        ('creation_order','ORDER BY id DESC','ORDER BY created_at DESC'),
        ('overstrict','AND receipt_file_id IS NULL','AND amount>1 AND receipt_file_id IS NULL'),
        ('return_none',').fetchone()',').fetchone() and None'),
        ('return_dict',').fetchone()',').fetchone() and {}'),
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
