"""R30 only: admission at generic/custom wrappers; permissive downstream seams.

The shared compact selector is a scratch dependency, never a production parser
fix. Original primary/request dependency guards remain at their existing bounds.
"""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
s=importlib.util.spec_from_file_location('compact_guard',ROOT/'T050-R-P11/variants.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
edit=base.edit;SOURCES=['miniapp/server.py','database.py'];EXPECT={}
G='''    if invoice['kind'] == 'reseller_request':
        with db._get_conn() as _selector_conn:
            req = _selector_conn.execute("SELECT * FROM reseller_requests WHERE id=?", (invoice['ref_id'],)).fetchone()
'''+''.join('    '+l for l in base.G.replace("if req['supply_model'] == 'fixed_product':","if req is not None and req['supply_model'] == 'fixed_product':").replace("raise HTTPException(403, 'composite_unsupported')","raise ValueError('composite_unsupported')").splitlines(True))
ENTRIES={'generic':'_complete_generic_gateway_payment','custom':'_complete_custom_gateway_payment'}
def variants(server,db):
    EXPECT.clear();ref=server
    ref=edit(ref,ENTRIES['generic'],'    if invoice["kind"] == "reseller_request":',G+'    if invoice["kind"] == "reseller_request":')
    ref=edit(ref,ENTRIES['custom'],'    if invoice["status"] == "completed":',G+'    if invoice["status"] == "completed":')
    yield 'reference',ref,db
    for e,fn in ENTRIES.items():
        def variant(name,a,b,marker='later',reason='composite later wrapper reached status/handoff'):
            key=e+'_'+name;EXPECT[key]=(e,marker,reason);return key,edit(ref,fn,a,b),db
        yield variant('omit',G,'')
        line=next(l for l in G.splitlines(True) if '_ids +=' in l)
        yield variant('primary_only',line,'')
        x=edit(ref,fn,G,'')
        if e=='generic':
            call='        await _complete_reseller_gateway_payment(db, tenant, invoice)'
            x=edit(x,fn,call,call+'\n'+''.join('    '+l for l in G.splitlines(True)))
        else:
            call='    db.update_custom_gateway_invoice_status(invoice["id"], "completed")'
            x=edit(x,fn,call,call+'\n'+G.rstrip())
        EXPECT[e+'_late']=(e,'later','composite later wrapper reached status/handoff');yield e+'_late',x,db
        yield variant('reason','composite_unsupported','unsupported',reason='explicit later wrapper composite reason')
        yield variant('strict_legacy',base.REQUEST,"'service_kind' in req.keys() and req['service_kind'] in ('legacy','composite')",'legacy','permitted wrapper remains allowed')
        yield variant('strict_missing',base.REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'",'None','permitted wrapper remains allowed')
        yield variant('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):",'unrelated','permitted wrapper remains allowed')
        yield variant('strict_nonfixed',G,"    if db.get_reseller_request(int(invoice['ref_id']))['supply_model'] != 'fixed_product':\n        raise ValueError('composite_unsupported')\n"+G,'nonfixed','permitted wrapper remains allowed')
        call='        await _complete_reseller_gateway_payment(db, tenant, invoice)' if e=='generic' else '    await _complete_generic_gateway_payment(db, tenant, invoice)'
        yield variant('skip_dispatch',call,'        pass' if e=='generic' else '    pass','legacy','exact wrapper db tenant invoice handoff')
        for label,a,b in [('invoice','invoice)','dict(invoice, ref_id=invoice["ref_id"]+1))'),('db','(db, tenant','(None, tenant'),('tenant',', tenant,',', None,')]:
            yield variant('wrong_'+label,call,call.replace(a,b),'legacy','exact wrapper db tenant invoice handoff')
    EXPECT['generic_result']=('generic','legacy','exact wrapper result');yield 'generic_result',edit(ref,ENTRIES['generic'],'        return {"status": "ok"}','        return None'),db
    fn=ENTRIES['custom'];call='    db.update_custom_gateway_invoice_status(invoice["id"], "completed")'
    for name,a,b,reason in [('skip_status',call,'    pass','selected custom invoice completed at actual handoff'),('wrong_status',call,call.replace('"completed"','"pending"'),'selected custom invoice completed at actual handoff'),('wrong_id',call,call.replace('invoice["id"]','invoice["id"]-1'),'selected custom invoice completed at actual handoff'),('repeat_gate','if invoice["status"] == "completed":','if False:','completed custom duplicate has no effects')]:
        EXPECT['custom_'+name]=('custom','legacy',reason);yield 'custom_'+name,edit(ref,fn,a,b),db
    x=edit(ref,fn,call+'\n','');anchor='    await _complete_generic_gateway_payment(db, tenant, invoice)'
    x=edit(x,fn,anchor,anchor+'\n'+call)
    EXPECT['custom_status_after_handoff']=('custom','legacy','selected custom invoice completed at actual handoff');yield 'custom_status_after_handoff',x,db
