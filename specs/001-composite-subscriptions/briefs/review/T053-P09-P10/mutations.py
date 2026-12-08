"""Deterministic mutations of real admission guards and their shared classifier."""
import ast
import json
from pathlib import Path
HERE=Path(__file__).resolve().parent
SERVER='miniapp/server.py'
IDENT='composite/identification.py'
SOURCES=[SERVER,IDENT]


def function(source,name,old,new,count=1):
    n=next(n for n in ast.parse(source).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
    lines=source.splitlines(True);part=''.join(lines[n.lineno-1:n.end_lineno])
    assert part.count(old)==count,(name,old,part.count(old),count)
    return ''.join(lines[:n.lineno-1])+part.replace(old,new)+''.join(lines[n.end_lineno:])


def select(file,name,*contains):
    ids=json.loads((HERE/'review-test-nodeids.json').read_text())
    rows=[n for n in ids if n.startswith('tests/integration/'+file+'.py::'+name) and all(c in n for c in contains)]
    assert rows,(file,name,contains)
    return rows


def p09(target='bank_reverse',mode='origin_order',initial='pending'):
    return select('test_composite_t053_p09_blupal_origins','test_blupal_origin_before_verification_and_claim',f'[{target}-{mode}-dict-{initial}]')


def p10(entry='return',target='bank_reverse',mode='origin_order',initial='pending'):
    return select('test_composite_t053_p10_custom_origins','test_custom_origin_admission',f'[{entry}-{target}-{mode}-dict-{initial}]')


def inter(mode):
    return select('test_composite_t053_p10_custom_origins','test_return_origin_interleavings',mode,'dict','bank_reverse')


def variants(baseline):
    server,ident=baseline[SERVER],baseline[IDENT]
    blu='api_blupal_webhook';custom='_complete_custom_gateway_payment';generic='_complete_generic_gateway_payment';web='api_custom_gateway_webhook';ret='api_custom_gateway_return';helper='_reject_composite_callback_invoice'
    pre='    _reject_composite_callback_invoice(db, invoice)\n'
    post='    current_invoice = _get_callback_invoice_for_admission(db, "blupal", invoice_id)\n    _reject_composite_callback_invoice(db, current_invoice or invoice)\n'
    handoff='    result = await blupal_payment.try_verify_and_finalize(db, invoice)\n'
    def one(name,path,source,tests,rule):return name,{path:source},tests,rule
    yield one('blupal-missing-early',SERVER,function(server,blu,pre,''),p09(),'FR005 before provider/payment')
    s=function(server,blu,pre,'')
    yield one('blupal-late-after-provider',SERVER,function(s,blu,handoff,handoff+pre),p09(),'FR005 early admission before provider')
    yield one('blupal-missing-post-await',SERVER,function(server,blu,post,''),p09(mode='origin_during_verify'),'FR084 origin change during provider await')
    yield one('blupal-stale-invoice',SERVER,function(server,blu,post,pre),p09(mode='invoice_marked_during_verify'),'FR084 fresh invoice marker after await')
    yield one('blupal-reject-disappeared-legacy',SERVER,function(server,blu,post,post+'    if not current_invoice:\n        return {"status": "ignored"}\n'),p09(mode='invoice_disappears'),'FR081 verified legacy snapshot survives disappearance')
    trace=select('test_composite_provider_callbacks_later','test_callbacks_later','[legacy-blupal]')
    yield one('blupal-extra-public-getter',SERVER,function(server,blu,'current_invoice = _get_callback_invoice_for_admission(db, "blupal", invoice_id)','current_invoice = db.get_blupal_invoice_by_invoice_id(invoice_id)'),trace,'FR081 native public getter order')
    for name,fn,entry in [('custom',custom,'custom'),('generic',generic,'generic')]:
        yield one(name+'-missing-admission',SERVER,function(server,fn,'        _reject_composite_callback_invoice(db, invoice)\n','        pass\n'),p10(entry),'FR005 each wrapper independently admits before effects')
        yield one(name+'-wrong-reseller-error',SERVER,function(server,fn,'raise ValueError("composite_unsupported") from exc','raise'),select('test_composite_settlement_wrappers_later','test_wrappers_later',f'[later-{name}]'),'FR005 wrapper-specific explicit reseller refusal')
    s=function(server,custom,'        _reject_composite_callback_invoice(db, invoice)\n','        pass\n')
    change='    db.update_custom_gateway_invoice_status(invoice["id"], "completed")\n'
    yield one('custom-late-after-status',SERVER,function(s,custom,change,change+pre),p10('custom'),'FR005 before invoice completion write')
    yield one('custom-completed-bypass',SERVER,function(server,custom,'    try:\n        kind = invoice["kind"]','    if invoice["status"] == "completed":\n        return\n    try:\n        kind = invoice["kind"]'),p10('custom',initial='completed'),'FR005 completed wrapper admission')
    yield one('generic-terminal-origin-bypass',SERVER,function(server,generic,'if invoice_is_composite(db, invoice, conn=conn):','if False:'),select('test_composite_t053_p10_custom_origins','test_generic_terminal_admission_without_new_parent_getters','dict','origin_order','bank_reverse'),'FR005 terminal orders retain origin protection')
    # Reintroduce the coder compatibility attempt: catches irrelevant getter faults.
    coder=(HERE/'P10-coder-source.py').read_text()
    n=next(n for n in ast.parse(coder).body if isinstance(n,ast.AsyncFunctionDef) and n.name==generic)
    replacement=''.join(coder.splitlines(True)[n.lineno-1:n.end_lineno])
    n=next(n for n in ast.parse(server).body if isinstance(n,ast.AsyncFunctionDef) and n.name==generic)
    old=''.join(server.splitlines(True)[n.lineno-1:n.end_lineno])
    yield one('generic-terminal-new-getter-fault-swallow',SERVER,function(server,generic,old,replacement),select('test_composite_t053_p10_custom_origins','test_generic_terminal_admission_without_new_parent_getters','dict','legacy','custom'),'FR081 avoid introducing and swallowing terminal parent getter faults')
    yield one('webhook-missing-admission',SERVER,function(server,web,pre,''),p10('webhook'),'FR005 webhook before log/status')
    s=function(server,web,pre,'')
    log='    db.log_webhook_event(gateway=gw_log_name, txn_id=ref_val, verified=True,\n                          status=str(parsed.get("success")), raw_body=json.dumps(body, ensure_ascii=False))\n'
    yield one('webhook-late-after-log',SERVER,function(s,web,log,log+pre),p10('webhook'),'FR005 webhook first SQL log must follow admission')
    yield one('webhook-completed-bypass',SERVER,function(server,web,pre,'    if invoice["status"] == "completed":\n        return {"status": "ok"}\n'+pre),p10('webhook',initial='completed'),'FR005 terminal callback must reject')
    yield one('webhook-skip-authenticity',SERVER,function(server,web,'if not gw.check_webhook_auth(headers, query, raw_body):','if False:'),select('test_composite_custom_webhook_upstream','test_custom_webhook_controls','[invalid_auth]'),'FR084 preserve webhook authentication')
    yield one('return-missing-initial',SERVER,function(server,ret,'    _admit_invoice(invoice)\n','    pass\n'),p10(),'FR005 return admission before amount compute')
    yield one('return-missing-compute-recheck',SERVER,function(server,ret,'            _recheck_admission()\n            result = await gw.verify(','            result = await gw.verify('),inter('origin_during_compute'),'FR084 compute await eligibility before provider')
    yield one('return-missing-verify-recheck',SERVER,function(server,ret,'            _recheck_admission()\n            ok = bool(result.get("success"))','            ok = bool(result.get("success"))'),inter('origin_low_verify'),'FR084 provider await before amount/admin/status')
    yield one('return-missing-error-recheck',SERVER,function(server,ret,'    except payment_engine.PaymentEngineError as e:\n        _recheck_admission()','    except payment_engine.PaymentEngineError as e:'),inter('origin_error_verify'),'FR084 verification errors recheck before failure write')
    yield one('return-stale-invoice-recheck',SERVER,function(server,ret,'_admit_invoice(current if current is not None else invoice)','_admit_invoice(invoice)'),inter('invoice_during_verify'),'FR084 current invoice marker')
    yield one('return-no-admin-await-recheck',SERVER,function(server,ret,'                    _recheck_admission()\n',''),select('test_composite_t053_p10_custom_origins','test_return_recheck_fallback_and_each_admin_await','[admin_send]'),'FR084 each notification await before next effect')
    yield one('return-no-fallback-recheck',SERVER,function(server,ret,'                verify_amount = invoice["amount_toman"]','                verify_amount = invoice["amount_toman"]\n                return HTMLResponse("synthetic fallback bypass")'),select('test_composite_t053_p10_custom_origins','test_return_recheck_fallback_and_each_admin_await','[compute_fallback]'),'FR084 amount fallback cannot bypass eligibility')
    yield one('return-reject-disappeared-legacy',SERVER,function(server,ret,'        _admit_invoice(current if current is not None else invoice)','        if current is None:\n            raise HTTPException(status_code=403, detail="composite_unsupported")\n        _admit_invoice(current)'),inter('invoice_disappears'),'FR081 original verified snapshot fallback')
    yield one('custom-recheck-wrong-configured-gateway',SERVER,function(server,'_get_callback_invoice_for_admission','"SELECT * FROM custom_gateway_invoices WHERE gateway_id = ? AND txn_id = ?",\n                    (gateway_id, txn_id),','"SELECT * FROM custom_gateway_invoices WHERE txn_id = ?",\n                    (txn_id,),'),select('test_composite_t053_p10_custom_origins','test_return_fresh_invoice_keeps_configured_gateway_scope'),'FR084 current invoice remains scoped to configured gateway')
    yield one('callback-skip-order-domain',SERVER,function(server,helper,'    get_conn = getattr(db, "_get_conn", None)','    if kind == "order":\n        return\n    get_conn = getattr(db, "_get_conn", None)'),p09()+p10('webhook'),'FR005 typed order domain')
    yield one('callback-skip-reseller-domain',SERVER,function(server,helper,'        with get_conn() as conn:\n            is_composite = invoice_is_composite(db, invoice, conn=conn)','        return'),select('test_composite_miniapp_blupal_reseller','test_composite_reseller_refused_before_settlement','product','dict'),'FR005 reseller classification before provider/settlement')
    edits={SERVER:function(server,helper,'if row_is_composite(invoice):','if False:'),IDENT:function(ident,'invoice_is_composite','if row_is_composite(invoice):','if False:')}
    yield 'invoice-marker-combined-loss',edits,p09(mode='invoice_marked_during_verify')+inter('invoice_during_verify'),'FR005 explicit invoice marker redundant protections removed together'
    yield one('classifier-ignore-order-marker',IDENT,function(ident,'_order_is_composite','if row_is_composite(order):','if False:'),p09('custom')+p10('custom','custom'),'Findings1 originating order only')
    yield one('classifier-ignore-origin-product',IDENT,function(ident,'_order_is_composite','return row_is_composite(_fetch_by_id(db, conn, "products", product_id))','return False'),p09(mode='origin_product')+p10(mode='origin_product'),'Findings1 originating bank product only')
    yield one('classifier-ignore-custom-product',IDENT,function(ident,'_order_is_composite','        return row_is_composite(\n            _fetch_by_id(db, conn, "custom_config_products", custom_product_id)\n        )','        return False'),p09('test','origin_product')+p10('generic','custom','origin_product'),'Findings1 custom/test originating product')
    yield one('classifier-ignore-renewal-target',IDENT,function(ident,'_order_is_composite','if _row_get(order, "is_renewal"):','if False:'),p09()+p10(),'FR005 owned renewal target')
    yield one('classifier-ignore-custom-origin',IDENT,function(ident,'_custom_is_composite','order_id = _row_get(service, "order_id")','order_id = None'),p09('custom')+p10('custom','test'),'Findings1 custom/test originating purchase')
    yield one('classifier-ignore-forward-origin',IDENT,function(ident,'_config_is_composite','order_id = _row_get(service, "order_id")','order_id = None'),p09('bank_forward')+p10('webhook','bank_forward'),'Findings1 bank forward origin')
    yield one('classifier-ignore-reverse-origin',IDENT,function(ident,'_config_is_composite','reverse_orders = _fetch_orders_by_config_id(db, conn, lookup_config_id)','reverse_orders = []'),p09()+p10(),'Findings2 NULL-forward same-owner reverse orders.config_id')
    yield one('classifier-ignore-origin-owner',IDENT,function(ident,'_matching_order_is_composite','if _row_get(order, "user_id") != expected_owner_id:','if False:'),p09(mode='foreign_origin')+p10('custom','custom','foreign_origin'),'FR084 foreign origin must not taint owned target')
    yield one('callback-overstrict-legacy',SERVER,function(server,helper,'if row_is_composite(invoice):','if invoice:'),p09(mode='legacy')+p10(mode='legacy'),'FR081 native callback remains allowed')
    yield one('classifier-overstrict-premigration',IDENT,function(ident,'row_is_composite','service_kind = _row_get(row, "service_kind")','service_kind = _row_get(row, "service_kind", COMPOSITE_SERVICE_KIND)'),p09(mode='premigration')+p10(mode='premigration'),'FR081 pre-migration rows without service_kind')
    yield one('classifier-overstrict-null-forward',IDENT,function(ident,'_config_is_composite','    product_id = _row_get(service, "product_id")','    if _row_get(service, "order_id") is None:\n        return True\n    product_id = _row_get(service, "product_id")'),p09(mode='legacy')+p10(mode='legacy'),'FR081 valid legacy NULL-forward bank')
    topup=select('test_composite_generic_topup','test_generic_topup_credit_message_isolation_repeat','composite','dict','1234')
    yield one('callback-overstrict-topup-domain',SERVER,function(server,helper,'    get_conn = getattr(db, "_get_conn", None)','    if kind == "wallet_topup":\n        raise HTTPException(status_code=403, detail="composite_unsupported")\n    get_conn = getattr(db, "_get_conn", None)'),topup,'FR081 topup with unrelated composite order remains allowed')
    yield one('callback-disclose-reference',SERVER,function(server,helper,'detail="composite_unsupported"','detail=f"composite_unsupported:{invoice[\'ref_id\']}"',count=2),p09()+p10('webhook'),'FR084 refusal excludes selected resource fields')
    yield one('custom-lost-repeat-barrier',SERVER,function(server,custom,'if invoice["status"] == "completed":','if False:'),p10('custom',mode='legacy'),'FR081 completed custom duplicate has no status or handoff effects')
