"""R51/R52 independent admin bindings; unchanged P27 SQL dependency reference."""
import ast,importlib.util
from pathlib import Path
SOURCES=['extra_gateway_admin.py','database.py'];EXPECT={}
HELPER='\ndef _r32_blocked_fixed(db, kind, ref_id):\n    if kind != "reseller_request":\n        return False\n    with db._get_conn() as conn:\n        product = conn.execute("SELECT p.service_kind FROM reseller_requests r JOIN products p ON p.id=r.supply_product_id WHERE r.id=? AND r.supply_model=\'fixed_product\'", (int(ref_id),)).fetchone()\n    return product is not None and "service_kind" in product.keys() and product["service_kind"] == "composite"\n\n'
WRONG_ORDER='\ndef _r32_wrong_order(db, kind, ref_id):\n    if kind != "reseller_request":\n        return False\n    order = db.get_order(ref_id)\n    product = db.get_product(order["product_id"]) if order is not None else None\n    return any(row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite" for row in (order, product))\n\n'
ALL='''
def _r32_all_invoices(db):
    with db._get_conn() as conn:
        return conn.execute("SELECT * FROM extra_gateway_invoices ORDER BY id DESC").fetchall()

'''
BIND='_r32_blocked_fixed, db, invoice["kind"], invoice["ref_id"]'
GATE='''        if await asyncio.to_thread('''+BIND+'''):
            await call.answer("Unsupported composite fixed-request admin decision", show_alert=True)
            return
'''
SHOW='''        blocked_ids = set()
        for invoice in await asyncio.to_thread(_r32_all_invoices, db):
            if await asyncio.to_thread('''+BIND+'''):
                blocked_ids.add(invoice["id"])
        if blocked_ids:
            await call.answer("Unsupported composite fixed-request admin list", show_alert=True)
            invoices = await asyncio.to_thread(db.list_extra_invoices, 50, key)
            invoices = [row for row in invoices if row["id"] not in blocked_ids]
        else:
            invoices = await _load_invoices(key)
'''
NAMES={'show':'_show_invoices','view':'cb_view_xgw_invoice','cancel':'cb_cancel_xgw_invoice','check':'cb_check_xgw_invoice'}
BOUND='selected admin refusal before render delete acknowledgment and verification'
LISTBOUND='selected admin mixed listing refuses before global housekeeping even outside page'
REASON='explicit selected admin decision refusal to authorized actor'
POS={'show':'permitted admin listing exact housekeeping then allowed controls and admin recipient','view':'permitted selected admin view exact amount reference controls actor then acknowledgment','cancel':'permitted selected admin cancel actual selected delete before success then exact gateway refresh','check':'permitted selected admin check exact acknowledgment processor invoice bot notifier then admin result'}
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def change(s,name,fn):
    n,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,(ast.AsyncFunctionDef,ast.FunctionDef)) and n.name==name];lines=s.splitlines(keepends=True)
    out=''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:]);ast.parse(out);return out

def variants(admin,db):
    spec=importlib.util.spec_from_file_location('accepted_P27',Path(__file__).parent.parent/'T050-R-P27/variants.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);_,sql=next(m.variants(db))
    ref=HELPER+ALL+admin;anchor='        invoices = await _load_invoices(key)\n';ref=change(ref,'_show_invoices',lambda s:once(s,anchor,SHOW))
    anchors={'view':'        meta = registry.GATEWAYS.get(invoice["gateway"]','cancel':'        await asyncio.to_thread(db.cancel_and_delete_extra_invoice, invoice_id)','check':'        await call.answer("در حال بررسی...")'}
    for caller in anchors:ref=change(ref,NAMES[caller],lambda s,c=caller:once(s,anchors[c],GATE+anchors[c]))
    yield 'reference',ref,sql
    def emit(caller,label,fn,entry,mode,reason,helper=''):
        out=helper+change(ref,NAMES.get(caller,caller),fn);assert out!=ref;ast.parse(out);key=caller+'_'+label;EXPECT[key]=[(entry,mode,reason)];return key,out,sql
    for caller in NAMES:
        entry='list' if caller=='show' else caller;gate=SHOW if caller=='show' else GATE;boundary=LISTBOUND if caller=='show' else BOUND
        yield emit(caller,'omit',lambda s,g=gate:once(s,g,anchor if g==SHOW else ''),entry,'protected',boundary)
        yield emit(caller,'invoice_namespace',lambda s:once(s,BIND,BIND.replace('invoice["ref_id"]','invoice["id"]')),entry,'protected',boundary)
        yield emit(caller,'wrong_ref',lambda s:once(s,BIND,BIND+'+1'),entry,'protected',boundary)
        yield emit(caller,'order_namespace',lambda s:once(s,BIND,BIND.replace('_r32_blocked_fixed','_r32_wrong_order')),entry,'protected',boundary,WRONG_ORDER)
        condition='if await asyncio.to_thread('+BIND+'):'
        yield emit(caller,'strict',lambda s:once(s,condition,'if invoice["kind"] == "reseller_request":'),entry,'legacy',POS[caller])
        yield emit(caller,'kind_collision',lambda s:once(s,BIND,BIND.replace('invoice["kind"]','"reseller_request"')),entry,'wallet_collision',POS[caller])
        for label,modified,mode in [
            ('unrelated',HELPER.replace('p.id=r.supply_product_id','1=1').replace("WHERE r.id=? AND r.supply_model='fixed_product'","WHERE r.id=? AND r.supply_model='fixed_product' AND p.service_kind='composite'"),'unrelated_request'),
            ('nonfixed',HELPER.replace(" AND r.supply_model='fixed_product'",''),'nonfixed')]:
            helper=modified.replace('_r32_blocked_fixed','_r32_wrong_selection')
            yield emit(caller,label,lambda s:once(s,BIND,BIND.replace('_r32_blocked_fixed','_r32_wrong_selection')),entry,mode,POS[caller],helper)
        reason='Unsupported composite fixed-request admin '+('list' if caller=='show' else 'decision')
        yield emit(caller,'reason',lambda s,r=reason:once(s,r,'Unavailable'),entry,'protected','explicit selected admin mixed listing composite alert' if caller=='show' else REASON)
        yield emit(caller,'alert',lambda s:once(s,'show_alert=True','show_alert=False') if caller=='show' else once(s,'"Unsupported composite fixed-request admin decision", show_alert=True','"Unsupported composite fixed-request admin decision", show_alert=False'),entry,'protected','explicit selected admin mixed listing composite alert' if caller=='show' else REASON)
    yield emit('show','late_housekeeping',lambda s:once(s,SHOW,'        invoices = await _load_invoices(key)\n'+SHOW),'list','protected',LISTBOUND)
    yield emit('show','page_limited_preflight',lambda s:once(s,'await asyncio.to_thread(_r32_all_invoices, db)','(await asyncio.to_thread(_r32_all_invoices, db))[:50]'),'list_outside','protected',LISTBOUND)
    yield emit('show','wrong_gateway',lambda s:once(s,'db.list_extra_invoices, 50, key','db.list_extra_invoices, 50, "tgstars"'),'list','protected','selected mixed list exact allowed IDs order controls and admin recipient')
    yield emit('show','drop_allowed',lambda s:once(s,'invoices = [row for row in invoices if row["id"] not in blocked_ids]','invoices = []'),'list','protected','selected mixed list exact allowed IDs order controls and admin recipient')
    def late_alert(s):
        line='            await call.answer("Unsupported composite fixed-request admin list", show_alert=True)'
        s=once(s,line,'            pass');return s+'\n        if blocked_ids:\n'+line+'\n'
    yield emit('show','alert_after_render',late_alert,'list','protected','selected listing alert before allowed controls')
    for caller in ('view','cancel','check'):
        yield emit(caller,'lookup_sibling',lambda s:once(s,'db.get_extra_invoice, invoice_id','db.get_extra_invoice, invoice_id-1'),caller,'protected',BOUND)
        yield emit(caller,'wrong_actor',lambda s:once(s,'admin_only(call.from_user.id)','admin_only(call.from_user.id+1)'),caller,'legacy',POS[caller])
    render='        await replace_admin_view(call, text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))'
    yield emit('view','late_render',lambda s:once(once(s,GATE,''),render,render+'\n'+GATE.rstrip()),'view','protected',BOUND)
    delete=anchors['cancel'];answer='        await call.answer("✅ فاکتور لغو و حذف شد.")'
    yield emit('cancel','late_delete',lambda s:once(once(s,GATE,''),delete,delete+'\n'+GATE.rstrip()),'cancel','protected',BOUND)
    yield emit('cancel','success_before_delete',lambda s:once(s,delete+'\n'+answer,answer+'\n'+delete),'cancel','legacy',POS['cancel'])
    ack=anchors['check'];process='        result, text = await egp.process_invoice(db, bot, invoice)'
    yield emit('check','late_ack',lambda s:once(once(s,GATE,''),ack,ack+'\n'+GATE.rstrip()),'check','protected',BOUND)
    yield emit('check','late_process',lambda s:once(once(s,GATE,''),process,process+'\n'+GATE.rstrip()),'check','protected',BOUND)
    yield emit('check','process_before_ack',lambda s:once(s,ack+'\n'+process,process+'\n'+ack),'check','legacy',POS['check'])
    for caller,label,a,b in [
        ('view','amount',"{invoice['amount_toman']:,}","{invoice['payable_amount']:,}"),
        ('view','check_keyboard',"callback_data=f\"check_xgw_invoice:{invoice['id']}\"","callback_data=f\"check_xgw_invoice:{invoice['ref_id']}\""),
        ('view','cancel_keyboard',"callback_data=f\"cancel_xgw_invoice:{invoice['id']}\"","callback_data=f\"cancel_xgw_invoice:{invoice['ref_id']}\""),
        ('view','recipient','replace_admin_view(call, text,','replace_admin_view(call.message, text,'),
        ('cancel','delete_sibling','db.cancel_and_delete_extra_invoice, invoice_id','db.cancel_and_delete_extra_invoice, invoice_id-1'),
        ('cancel','refresh_key','_show_invoices(call, invoice["gateway"])','_show_invoices(call, "tgstars")'),
        ('cancel','omit_delete',delete,'        pass'),
        ('check','invoice','egp.process_invoice(db, bot, invoice)','egp.process_invoice(db, bot, dict(invoice, id=invoice["id"]-1))'),
        ('check','bot','egp.process_invoice(db, bot, invoice)','egp.process_invoice(db, None, invoice)'),
        ('check','notifier','egp.process_invoice(db, bot, invoice)','egp.process_invoice(db, bot, invoice, None)'),
        ('check','result','call.message.answer(text or','call.message.answer("wrong-result" or'),
        ('check','recipient','await call.message.answer(text or "✅ پرداخت تایید و تحویل داده شد.")','await bot.send_message(call.from_user.id+1, text or "✅ پرداخت تایید و تحویل داده شد.")')]:
        yield emit(caller,label,lambda s,a=a,b=b:once(s,a,b),caller,'legacy',POS[caller])
    for label,a,b in [('drop_expire','await asyncio.to_thread(db.expire_stale_extra_invoices)','pass'),('drop_purge','await asyncio.to_thread(db.purge_old_extra_invoices, 7)','pass'),('purge_age','db.purge_old_extra_invoices, 7','db.purge_old_extra_invoices, 1'),('limit','db.list_extra_invoices, 50, gateway','db.list_extra_invoices, 1, gateway'),('gateway','db.list_extra_invoices, 50, gateway','db.list_extra_invoices, 50, "tgstars"')]:
        yield emit('_load_invoices',label,lambda s,a=a,b=b:once(s,a,b),'loader','protected','selected admin loader protects global SQL expiry purge and selected listing' if label in ('drop_expire','drop_purge') else 'selected direct loader exact expire purge7 list50key and native SQL rows')
    for label,a,b in [('view_id',"callback_data=f\"view_xgw_invoice:{inv['id']}\"","callback_data=f\"view_xgw_invoice:{inv['ref_id']}\""),('cancel_id',"callback_data=f\"cancel_xgw_invoice:{inv['id']}\"","callback_data=f\"cancel_xgw_invoice:{inv['ref_id']}\""),('check_id',"callback_data=f\"check_xgw_invoice:{inv['id']}\"","callback_data=f\"check_xgw_invoice:{inv['ref_id']}\""),('amount',"{inv['amount_toman']:,}","{inv['payable_amount']:,}")]:
        yield emit('invoices_kb',label,lambda s,a=a,b=b:once(s,a,b),'list','legacy',POS['show'])
