"""R10 scratch-only request/list preflight, preserving actual SQL and tier body."""
import ast
SOURCES=['database.py']
ENTRIES=['approve_reseller_request_payment','complete_reseller_request_gateway_payment']
def edit(s,fn,old,new):
 n=next(n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.FunctionDef) and n.name==fn)
 lines=s.splitlines(True);b=''.join(lines[n.lineno-1:n.end_lineno]);assert b.count(old)==1,(fn,old,b.count(old))
 return ''.join(lines[:n.lineno-1])+b.replace(old,new,1)+''.join(lines[n.end_lineno:])
G='''            def _marked(row):
                return row is not None and 'service_kind' in row.keys() and row['service_kind'] == 'composite'
            if _marked(req) or _marked(conn.execute('SELECT * FROM products WHERE id=?', (req['supply_product_id'],)).fetchone()):
                raise ValueError('composite_unsupported')
            if req is not None and req['supply_model'] == 'fixed_product':
                import json, re
                _ids = [req['supply_product_id']]
                _match = re.search(r'\\[\\[RESSELLER_SUPPLY_ITEMS:(\[.*?\])\\]\\]', req['request_text'] or '')
                if _match:
                    _ids += [x['product_id'] for x in json.loads(_match.group(1))]
                if _marked(req) or any(_marked(conn.execute('SELECT * FROM products WHERE id=?', (_pid,)).fetchone()) for _pid in _ids):
                    raise ValueError('composite_unsupported')
'''
def variants(s):
 ref=s
 for fn in ENTRIES:ref=edit(ref,fn,'            tier = conn.execute(',G+'            tier = conn.execute(')
 yield 'reference',ref
 for fn in ENTRIES:
  prefix='manual' if fn==ENTRIES[0] else 'gateway'
  for name,old,new in [
   ('omit',G,''),('primary_only',"_ids += [x['product_id'] for x in json.loads(_match.group(1))]","_ids += []"),
   ('reason',"                    raise ValueError('composite_unsupported')","                    raise ValueError('unsupported')"),
   ('strict',"if _marked(req) or any(","if True or _marked(req) or any("),
   ('owner','self.switch_agent_tier(req["user_id"], req["tier_code"])','self.switch_agent_tier(6102, req["tier_code"])'),
   ('tier','self.switch_agent_tier(req["user_id"], req["tier_code"])','self.switch_agent_tier(req["user_id"], "vip")'),
   ('status','next_status = "completed" if simple else "awaiting_bot_info"','next_status = "completed"')]:yield prefix+'_'+name,edit(ref,fn,old,new)
  active='awaiting_payment_review' if prefix=='manual' else 'awaiting_payment'
  repeated=edit(ref,fn,'req["status"] != "'+active+'"','req["status"] not in ("'+active+'", "awaiting_bot_info")')
  yield prefix+'_repeat',edit(repeated,fn,"AND status='"+active+"'","AND status IN ('"+active+"','awaiting_bot_info')")
  # Same successful switch count: switch before transaction commits, snapshot differs.
  old='        if req["tier_code"]:\n            self.switch_agent_tier(req["user_id"], req["tier_code"])\n'
  moved=edit(ref,fn,old,'')
  yield prefix+'_early_switch',edit(moved,fn,'            cur = conn.execute(', '            self.switch_agent_tier(req["user_id"], req["tier_code"])\n            cur = conn.execute(')
  # Guard after actual committed first SQL effect, still before tier switch.
  moved=edit(ref,fn,G,'')
  late=G.replace('            ','        ')
  late='        with self._get_conn() as conn:\n'+G
  yield prefix+'_late',edit(moved,fn,'        if req["tier_code"]:\n',late+'        if req["tier_code"]:\n')
 yield 'manual_reviewer',edit(ref,ENTRIES[0],'(next_status, admin_id, request_id)','(next_status, 6102, request_id)')
 yield 'gateway_reviewer',edit(ref,ENTRIES[1],'SET status=?, updated_at=CURRENT_TIMESTAMP','SET reviewed_by=6102, status=?, updated_at=CURRENT_TIMESTAMP')
