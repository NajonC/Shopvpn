"""R31/R32 caller-specific L admission before verifier or unconditional log.

References are source-derived endpoint patches only; real verification/SQL and
settlement remain. Compact selector parsing is a scratch dependency, no decoder
fix. Mutations preserve valid inputs and independent effect observations.
"""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
s=importlib.util.spec_from_file_location('compact_guard',ROOT/'T050-R-P11/variants.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
edit=base.edit;SOURCES=['miniapp/server.py','database.py'];EXPECT={}
G='''    if invoice is not None and invoice['kind'] == 'reseller_request':
        with db._get_conn() as _selector_conn:
            req = _selector_conn.execute("SELECT * FROM reseller_requests WHERE id=?", (invoice['ref_id'],)).fetchone()
'''+''.join('    '+l for l in base.G.replace("if req['supply_model'] == 'fixed_product':","if req is not None and req['supply_model'] == 'fixed_product':").splitlines(True))
PG='''    with db._get_conn() as _callback_conn:
        invoice = _callback_conn.execute("SELECT * FROM crypto_invoices WHERE txn_id=?", (txn_id,)).fetchone()
'''+G
ENTRIES={e:'api_'+e+'_webhook' for e in ('abangateway','blupal','plisio')}
LOGS={e:('    db.log_webhook_event(gateway="'+e+'", txn_id=invoice_id, verified=(result == "verified_now"),\n                          status=result, raw_body=json.dumps(body, ensure_ascii=False))' if e!='plisio' else '    db.log_webhook_event(gateway="plisio", txn_id=txn_id, verified=True, status=status,\n                          raw_body=json.dumps(body, ensure_ascii=False))') for e in ENTRIES}
def variants(server,db):
    EXPECT.clear();ref=server
    for e,fn in ENTRIES.items():
        if e=='plisio':ref=edit(ref,fn,'    db = tenant.db\n','    db = tenant.db\n'+PG)
        else:
            anchor='    result = await '+e+'_payment.try_verify_and_finalize(db, invoice)'
            ref=edit(ref,fn,anchor,G+anchor)
    yield 'reference',ref,db
    for e,fn in ENTRIES.items():
        guard=PG if e=='plisio' else G;log=LOGS[e]
        def variant(name,a,b,marker='later',reason='composite later callback reached verification/log/status/settlement'):
            key=e+'_'+name;EXPECT[key]=(e,marker,reason);return key,edit(ref,fn,a,b),db
        yield variant('omit',guard,'')
        line=next(l for l in guard.splitlines(True) if '_ids +=' in l)
        yield variant('primary_only',line,'')
        x=edit(ref,fn,guard,'')
        anchor='    if invoice["kind"] == "reseller_request":' if e=='plisio' else '    db.log_webhook_event(gateway="'+e+'", txn_id=invoice_id, verified=(result == "verified_now"),'
        x=edit(x,fn,anchor,guard+anchor)
        EXPECT[e+'_late']=(e,'later','composite later callback reached verification/log/status/settlement');yield e+'_late',x,db
        yield variant('reason','composite_unsupported','unsupported',reason='explicit later callback composite reason')
        yield variant('strict_legacy',base.REQUEST,"'service_kind' in req.keys() and req['service_kind'] in ('legacy','composite')",'legacy','permitted callback remains allowed')
        yield variant('strict_missing',base.REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'",'None','permitted callback remains allowed')
        yield variant('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):",'unrelated','permitted callback remains allowed')
        prefix="    if invoice is not None and invoice['kind']=='reseller_request' and db.get_reseller_request(int(invoice['ref_id']))['supply_model'] != 'fixed_product':\n        raise HTTPException(403,'composite_unsupported')\n"
        # For Plisio selected invoice must first be resolved; prefix belongs after
        # its raw lookup, immediately before G.
        yield variant('strict_nonfixed',G,prefix+G,'nonfixed','permitted callback remains allowed')
        call='        await _complete_reseller_gateway_payment(db, tenant, invoice)'
        yield variant('skip_handoff',call,'        pass','legacy','exact selected callback invoice tenant handoff')
        yield variant('wrong_handoff',call,call.replace('invoice)','dict(invoice,ref_id=invoice["ref_id"]+1))'),'legacy','exact selected callback invoice tenant handoff')
        lookup='    invoice = db.get_crypto_invoice_by_txn(txn_id)' if e=='plisio' else '    invoice = db.get_'+e+'_invoice_by_invoice_id(invoice_id)'
        yield variant('wrong_lookup',lookup,lookup.replace('(txn_id)','("sibling-external")').replace('(invoice_id)','("sibling-external")'),'legacy','exact selected callback invoice tenant handoff')
        yield variant('skip_log',log,'    pass','legacy','provider completion and committed log precede actual handoff')
        for label,a,b in [('gateway','gateway="'+e+'"','gateway="wrong"'),('txn','txn_id='+('txn_id' if e=='plisio' else 'invoice_id'),'txn_id="wrong"'),('verified','verified='+('True' if e=='plisio' else '(result == "verified_now")'),'verified=False'),('status','status='+('status' if e=='plisio' else 'result'),'status="wrong"')]:
            yield variant('log_'+label,log,log.replace(a,b),'legacy','exact persisted verified callback log data')
        if e!='plisio':
            call='    result = await '+e+'_payment.try_verify_and_finalize(db, invoice)'
            yield variant('wrong_verify_invoice',call,call.replace('invoice)','dict(invoice,invoice_id="sibling-external"))'),'legacy','provider completion and committed log precede actual handoff')
            # Same count: log verified_now before the real verifier. Actual final
            # verification still occurs; the log-time selected status detects it.
            x=edit(ref,fn,log+'\n','');x=edit(x,fn,call,'    result = "verified_now"\n'+log+'\n'+call)
            EXPECT[e+'_log_before_verify']=(e,'legacy','permitted log has exact provider status before settlement');yield e+'_log_before_verify',x,db
        else:
            # Independent first-effect mutant: only verified log crosses guard.
            # Status/current lookup/settlement remain strictly AFTER the guard.
            x=edit(ref,fn,log+'\n','');x=edit(x,fn,PG,log+'\n'+PG)
            EXPECT[e+'_log_before_guard']=(e,'later','composite later callback reached verification/log/status/settlement');yield e+'_log_before_guard',x,db
            call='    db.update_crypto_invoice_status(txn_id, "completed", currency=currency)'
            yield variant('wrong_currency',call,call.replace('currency=currency','currency="WRONG"'),'legacy','exact selected callback currency')
            yield variant('skip_status',call,'    pass','legacy','provider completion and committed log precede actual handoff')
            x=edit(ref,fn,log+'\n','');anchor='    invoice = db.get_crypto_invoice_by_txn(txn_id)';x=edit(x,fn,anchor,anchor+'\n'+log)
            EXPECT[e+'_lookup_before_log']=(e,'legacy','permitted Plisio log precedes current lookup');yield e+'_lookup_before_log',x,db
    # One shared-helper mutation runs all three independent actual endpoint cases,
    # with every affected expected assertion required, not three duplicate edits.
    helper='_complete_reseller_gateway_payment'
    for name,a,b,reason in [('recipient','"chat_id": req["user_id"]','"chat_id": invoice["user_id"]','exact callback requester token and continuation'),('token','{tenant.bot_token}','wrong-token','exact callback requester token and continuation'),('continuation','resreq_continue:{request_id}','resreq_continue:{request_id+1}','exact callback requester token and continuation')]:
        EXPECT['shared_'+name]=[(e,'legacy',reason) for e in ENTRIES];yield 'shared_'+name,edit(ref,helper,a,b),db
    old='    if not await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id):\n        return False\n'
    replacement='    _prior_req = db.get_reseller_request(request_id)\n    if not _prior_req or _prior_req["status"] != "awaiting_payment":\n        return False\n'
    x=edit(ref,helper,old,replacement)
    x=edit(x,helper,'    tier = await asyncio.to_thread(db.get_reseller_tier, req["tier_code"])','    req = dict(req,status="awaiting_bot_info")\n    tier = await asyncio.to_thread(db.get_reseller_tier, req["tier_code"])')
    x=edit(x,helper,'    return True\n','    await asyncio.to_thread(db.complete_reseller_request_gateway_payment, request_id)\n    return True\n')
    EXPECT['shared_notice_before_sql']=[(e,'legacy','callback selected SQL and log committed before notice') for e in ENTRIES];yield 'shared_notice_before_sql',x,db
