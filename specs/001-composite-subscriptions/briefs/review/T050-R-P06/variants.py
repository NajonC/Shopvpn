"""R09 owner-write-set reference; actual PATCH body and SQL preserved."""
import ast
SOURCES=['admin_panel/server.py']
FN='api_edit_reseller'
def edit(s,fn,old,new):
 ns=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==fn];assert len(ns)==1
 n=ns[0];lines=s.splitlines(True);b=''.join(lines[n.lineno-1:n.end_lineno]);assert b.count(old)==1,(fn,old,b.count(old))
 return ''.join(lines[:n.lineno-1])+b.replace(old,new,1)+''.join(lines[n.end_lineno:])
SELECT='''        _ids = {pid for pid, qty in normalized}
        if "supply_products" in getattr(body, "model_fields_set", set()):
            _ids |= {int(x['product_id']) for x in db.get_reseller_product_inventory(tg_id)}
'''
PRED="_product is not None and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'"
G='''    if body.supply_model == "fixed_product":
'''+SELECT+'''        for _pid in _ids:
            _product = db.get_product(_pid)
            if '''+PRED+''':
                raise HTTPException(403, 'composite_unsupported')
'''
ANCHOR='    if body.owner_name is not None:\n'
def variants(s):
 ref=edit(s,FN,ANCHOR,G+ANCHOR);yield 'reference',ref
 yield 'omit',edit(ref,FN,G,'')
 yield 'submitted_only',edit(ref,FN,SELECT,'        _ids = {pid for pid, qty in normalized}\n')
 yield 'late_profile',edit(edit(ref,FN,G,''),FN,'        db.update_user_profile(tg_id, first_name=body.owner_name)\n','        db.update_user_profile(tg_id, first_name=body.owner_name)\n'+G)
 yield 'reason',edit(ref,FN,"'composite_unsupported'","'unsupported'")
 for name,p in [('legacy',"'service_kind' in _product.keys() and _product['service_kind'] == 'legacy'"),('missing',"'service_kind' not in _product.keys()"),('other_owner',"any('service_kind' in _r.keys() and _r['service_kind'] == 'composite' for _r in (db.get_product(_p['id']) for _p in db.get_all_products()))")]:
  yield 'strict_'+name,edit(ref,FN,PRED,'_product is not None and (('+PRED+') or ('+p+'))')
 for name,old,new in [
 ('sign','target - current','current - target'),
 ('wrong_owner','db.adjust_reseller_product_credit(tg_id, pid,','db.adjust_reseller_product_credit(6102, pid,'),
 ('wrong_product','db.adjust_reseller_product_credit(tg_id, pid,','db.adjust_reseller_product_credit(tg_id, normalized[0][0],'),
 ('wrong_amount','target - current','target - current + 1'),
 ('wrong_admin','admin_id=admin["id"]','admin_id=1'),
 ('wrong_log','reason="تنظیم چندمحصولی نمایندگی از پنل مدیریت"','reason="wrong"'),
 ('wrong_profile','first_name=body.owner_name','first_name="Wrong owner"'),
 ('wrong_status','db.set_reseller_status(tg_id, body.enabled)','db.set_reseller_status(tg_id, True)'),
 ('wrong_panel','db.set_reseller_panel(tg_id, body.panel_server_id)','db.set_reseller_panel(tg_id, None)'),
 ('wrong_model','normalized[0][0] if normalized else None','1 if normalized else None'),
 ('wrong_audit_owner','"reseller", tg_id)','"reseller", 6102)'),
 ('wrong_audit_actor','db.log_admin_action(admin["id"],','db.log_admin_action(1,'),
 ('payload','return {"ok": True}','return {"ok": False}')]:yield name,edit(ref,FN,old,new)
 audit=next(l+'\n' for l in ref.splitlines() if l.startswith('    db.log_admin_action(admin["id"], "reseller_level2_edit"'))
 yield 'audit_before_adjust',edit(edit(ref,FN,audit,''),FN,'    if body.supply_model is not None:\n',audit+'    if body.supply_model is not None:\n')
 yield 'omit_adjust',edit(ref,FN,'if target != current:','if False:')
 yield 'submitted_iteration',edit(ref,FN,'for pid in set(existing) | set(wanted):','for pid in set(wanted):')
