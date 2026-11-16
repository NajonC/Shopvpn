"""Supplemental critical ordering/recovery mutations; originalcampaign retained."""
import ast
SOURCES=['handlers_user.py']
def variants(source):
    tree=ast.parse(source);fn=next(n for n in ast.walk(tree) if isinstance(n,ast.AsyncFunctionDef) and n.name=='reseller_request_receipt_catch')
    lines=source.splitlines(keepends=True);body=''.join(lines[fn.lineno-1:fn.end_lineno])
    yield 'reference',source
    statement='                (await asyncio.to_thread(db.set_topup_receipt, topup["id"], file_id, receipt_type))\n'
    assert body.count(statement)==1
    anchor='                        (await asyncio.to_thread(db.set_topup_admin_message, topup["id"], admin_id, sent.message_id))\n'
    assert body.count(anchor)==1
    changed=body.replace(statement,'').replace(anchor,anchor+statement)
    mutant=''.join(lines[:fn.lineno-1])+changed+''.join(lines[fn.end_lineno:]);ast.parse(mutant);yield 'receipt_after_delivery',mutant
    start=body.index('        try:\n            topup =');tail=body[start:]
    old='            except Exception:\n                log.exception('
    assert tail.count(old)==1
    tail=tail.replace(old,'            except Exception:\n                if (await asyncio.to_thread(db.get_topup, topup["id"]))["receipt_file_id"] is not None:\n                    await asyncio.to_thread(db.set_topup_receipt, topup["id"], None, receipt_type)\n                log.exception(')
    mutant=''.join(lines[:fn.lineno-1])+body[:start]+tail+''.join(lines[fn.end_lineno:]);ast.parse(mutant);yield 'undo_receipt_on_downstream_failure',mutant
