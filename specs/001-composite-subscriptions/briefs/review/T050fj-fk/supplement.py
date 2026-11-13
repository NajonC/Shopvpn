"""Final review supplements: expiry duration and explicit legacy permissiveness."""
import ast
import verify
from variants import variants,once,change

def supplements(web,stock,db):
    ref=list(variants(web,stock,db))[0][1]
    yield 'reference',ref,stock,db
    yield 'reject_explicit_legacy',change(ref,'api_create_order',lambda s:once(s,'product["service_kind"] == "composite"','product["service_kind"] in {"composite","legacy"}')),stock,db
    node=next(n for n in ast.walk(ast.parse(db)) if isinstance(n,ast.FunctionDef) and n.name=='take_unused_configs')
    lines=db.splitlines(True);part=''.join(lines[node.lineno-1:node.end_lineno]);mut=once(part,'timedelta(days=duration_days)','timedelta(days=duration_days+1)')
    yield 'wrong_expiry',ref,stock,''.join(lines[:node.lineno-1])+mut+''.join(lines[node.end_lineno:])

verify.variants=supplements
verify.HERE=verify.HERE/'supplement'
verify.main()
