"""R48/R49 independent registered admission and exact Telegram adapter variants."""
import ast
SOURCES=['extra_gateway_user.py'];EXPECT={}
HELPER='\ndef _r30_blocked_fixed(db, kind, ref_id):\n    if kind != "reseller_request":\n        return False\n    with db._get_conn() as conn:\n        product = conn.execute("SELECT p.service_kind FROM reseller_requests r JOIN products p ON p.id=r.supply_product_id WHERE r.id=? AND r.supply_model=\'fixed_product\'", (int(ref_id),)).fetchone()\n    return product is not None and "service_kind" in product.keys() and product["service_kind"] == "composite"\n\n'
WRONG_ORDER='\ndef _r30_wrong_order(db, kind, ref_id):\n    if kind != "reseller_request":\n        return False\n    order = db.get_order(ref_id)\n    product = db.get_product(order["product_id"]) if order is not None else None\n    return any(row is not None and "service_kind" in row.keys() and row["service_kind"] == "composite" for row in (order, product))\n\n'
BIND='_r30_blocked_fixed, db, invoice["kind"], invoice["ref_id"]'
GATES={
 'pre':'''        if invoice and await asyncio.to_thread('''+BIND+'''):
            await query.answer(ok=False, error_message="Unsupported composite fixed-request Stars precheckout")
            return
''',
 'success':'''        invoice = await asyncio.to_thread(db.get_extra_invoice, invoice_id)
        if invoice and await asyncio.to_thread('''+BIND+'''):
            await message.answer("Unsupported composite fixed-request Stars payment")
            return
''',
 'callback':'''        if invoice and await asyncio.to_thread('''+BIND+'''):
            await call.answer("Unsupported composite fixed-request invoice status", show_alert=True)
            return
'''}
NAMES={'pre':'stars_pre_checkout','success':'stars_successful_payment','callback':'cb_check_extra_gateway'}
ANCHORS={'pre':'        ok = bool(','success':'        notifier = egp._order_notifiers.get(id(db))','callback':'        await call.answer("در حال بررسی وضعیت پرداخت...")'}
BOUND='selected registered refusal precedes authorization progress and processor'
POS={'pre':'permitted precheckout exact selected payable lookup then positive payer authorization','success':'permitted successful payment exact invoice payer amount currency charge notifier before payer result','callback':'permitted callback progress exact selected invoice notifier then caller result'}
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def change(s,name,fn):
    n,=[n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.AsyncFunctionDef) and n.name==name];lines=s.splitlines(keepends=True)
    out=''.join(lines[:n.lineno-1])+fn(''.join(lines[n.lineno-1:n.end_lineno]))+''.join(lines[n.end_lineno:]);ast.parse(out);return out

def variants(user):
    ref=HELPER+user
    for caller in NAMES:ref=change(ref,NAMES[caller],lambda s,c=caller:once(s,ANCHORS[c],GATES[c]+ANCHORS[c]))
    yield 'reference',ref
    def emit(caller,label,fn,mode,reason,helper=''):
        out=helper+change(ref,NAMES[caller],fn);assert out!=ref;ast.parse(out)
        key=caller+'_'+label;EXPECT[key]=[(caller,mode,reason)];return key,out
    for caller in NAMES:
        gate=GATES[caller]
        yield emit(caller,'omit',lambda s,g=gate:once(s,g,''),'protected',BOUND)
        yield emit(caller,'invoice_namespace',lambda s:once(s,BIND,BIND.replace('invoice["ref_id"]','invoice["id"]')),'protected',BOUND)
        yield emit(caller,'wrong_ref',lambda s:once(s,BIND,BIND+'+1'),'protected',BOUND)
        yield emit(caller,'order_namespace',lambda s:once(s,BIND,BIND.replace('_r30_blocked_fixed','_r30_wrong_order')),'protected',BOUND,WRONG_ORDER)
        yield emit(caller,'strict',lambda s:once(s,'if invoice and await asyncio.to_thread('+BIND+'):','if invoice and invoice["kind"] == "reseller_request":'),'legacy',POS[caller])
        yield emit(caller,'kind_collision',lambda s:once(s,BIND,BIND.replace('invoice["kind"]','"reseller_request"')),'wallet_collision',POS[caller])
        for label,modified,mode in [
            ('unrelated',HELPER.replace('p.id=r.supply_product_id','1=1').replace("WHERE r.id=? AND r.supply_model='fixed_product'","WHERE r.id=? AND r.supply_model='fixed_product' AND p.service_kind='composite'"),'unrelated_request'),
            ('nonfixed',HELPER.replace(" AND r.supply_model='fixed_product'",''),'nonfixed')]:
            helper=modified.replace('_r30_blocked_fixed','_r30_wrong_selection')
            yield emit(caller,label,lambda s:once(s,BIND,BIND.replace('_r30_blocked_fixed','_r30_wrong_selection')),mode,POS[caller],helper)
        reason='Unsupported composite fixed-request '+{'pre':'Stars precheckout','success':'Stars payment','callback':'invoice status'}[caller]
        yield emit(caller,'reason',lambda s,r=reason:once(s,r,'Unavailable'),'protected','explicit selected registered composite refusal')
        yield emit(caller,'lookup_sibling',lambda s:once(s,'db.get_extra_invoice, invoice_id','db.get_extra_invoice, invoice_id-1'),'protected',BOUND)
    yield emit('pre','late_positive',lambda s:once(s,GATES['pre'],'        await query.answer(ok=True)\n'+GATES['pre']),'protected',BOUND)
    yield emit('pre','payable_binding',lambda s:once(s,'egp.ref_still_payable(db, invoice)','egp.ref_still_payable(db, dict(invoice, id=invoice["id"]-1))'),'legacy',POS['pre'])
    yield emit('pre','skip_payable',lambda s:once(s,'await egp.ref_still_payable(db, invoice)','True'),'legacy',POS['pre'])
    yield emit('pre','refuse_allowed',lambda s:once(s,'await query.answer(ok=True)','await query.answer(ok=False)'),'legacy',POS['pre'])
    success_call='''        text = await egp.process_stars_payment(
            db, bot, invoice_id, message.from_user.id, payment.total_amount, payment.currency,
            payment.telegram_payment_charge_id, notifier,
        )'''
    def success_late(s):
        s=once(s,GATES['success'],'');return once(s,success_call,success_call+'\n'+GATES['success'].rstrip())
    yield emit('success','late_processor',success_late,'protected',BOUND)
    for label,a,b in [
        ('invoice','db, bot, invoice_id, message.from_user.id','db, bot, invoice_id-1, message.from_user.id'),
        ('payer','invoice_id, message.from_user.id, payment.total_amount','invoice_id, message.from_user.id+1, payment.total_amount'),
        ('amount','payment.total_amount, payment.currency','payment.total_amount+1, payment.currency'),
        ('currency','payment.total_amount, payment.currency','payment.total_amount, "USD"'),
        ('charge','payment.telegram_payment_charge_id, notifier','"wrong-charge", notifier'),
        ('notifier','payment.telegram_payment_charge_id, notifier','payment.telegram_payment_charge_id, None'),
        ('bot','db, bot, invoice_id,','db, None, invoice_id,'),
        ('result','await message.answer(text)','await message.answer("wrong-result")'),
        ('recipient','await message.answer(text)','await bot.send_message(message.from_user.id+1, text)')]:
        yield emit('success',label,lambda s,a=a,b=b:once(s,a,b),'legacy',POS['success'])
    yield emit('success','early_reply',lambda s:once(s,success_call,'        await message.answer(payment.invoice_payload)\n'+success_call),'legacy',POS['success'])
    yield emit('callback','late_progress',lambda s:once(once(s,GATES['callback'],''),ANCHORS['callback'],ANCHORS['callback']+'\n'+GATES['callback'].rstrip()),'protected',BOUND)
    process='        result, text = await egp.process_invoice(db, bot, invoice, egp._order_notifiers.get(id(db)))'
    yield emit('callback','late_processor',lambda s:once(once(s,GATES['callback'],''),process,process+'\n'+GATES['callback'].rstrip()),'protected',BOUND)
    for label,a,b in [
        ('invoice','egp.process_invoice(db, bot, invoice,','egp.process_invoice(db, bot, dict(invoice, id=invoice["id"]-1),'),
        ('notifier','egp.process_invoice(db, bot, invoice, egp._order_notifiers.get(id(db)))','egp.process_invoice(db, bot, invoice, None)'),
        ('bot','egp.process_invoice(db, bot, invoice,','egp.process_invoice(db, None, invoice,'),
        ('progress','await call.answer("در حال بررسی وضعیت پرداخت...")','await call.answer("wrong-progress")'),
        ('result','await call.message.answer(text)','await call.message.answer("wrong-result")'),
        ('recipient','await call.message.answer(text)','await bot.send_message(call.from_user.id+1, text)')]:
        yield emit('callback',label,lambda s,a=a,b=b:once(s,a,b),'legacy',POS['callback'])
