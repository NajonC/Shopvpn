"""R26/R27 scratch reference: stored L before each caller's first effect.

Original16 reference supplies unchanged request-marker/producer dependencies.
No decoder or production implementation is changed.
"""
import importlib.util
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent

def load(name, path):
    s=importlib.util.spec_from_file_location(name,path); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
old=load('original16',ROOT/'T050jx-jy/variants.py')
base=load('stored_selector',ROOT/'T050-R-P11/variants.py')
edit=base.edit; SOURCES=['handlers_user.py']
FUN=[('choose','reseller_request_choose_payment','        allowed ='),('phone','reseller_request_payment_phone','        key ='),('receipt','reseller_request_receipt_catch','            file_id, receipt_type = _receipt_payload(message)')]
OLD="        selected = await asyncio.to_thread(db.get_product, req['supply_product_id']) if req['supply_model'] == 'fixed_product' and req['supply_product_id'] else None\n        if ('service_kind' in req.keys() and req['service_kind'] == 'composite') or (selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite'):\n            raise ValueError('composite_unsupported')\n"
G=base.G.replace("raise HTTPException(403, 'composite_unsupported')", "raise ValueError('composite_unsupported')")
def guard(entry):return ''.join((' '*8 if entry=='receipt' else ' '*4)+line for line in G.splitlines(True))
EXPECT={}
def variants(source):
    EXPECT.clear(); ref=next(old.variants(source))[1]
    for e,fn,anchor in FUN:
        prior=''.join('    '+l for l in OLD.splitlines(True)) if e=='receipt' else OLD
        ref=edit(ref,fn,prior,guard(e))
    yield 'reference', ref
    for e,fn,anchor in FUN:
        g=guard(e)
        def v(name,a,b,marker='later',reason='composite later payment reached SQL/invoice/file/forward'):
            key=e+'_'+name;EXPECT[key]=(e,marker,reason);return key,edit(ref,fn,a,b)
        yield v('omit',g,'')
        yield v('primary_only',next(l for l in g.splitlines(True) if '_ids +=' in l),'')
        late={'choose':'        amount =','phone':'            await state.clear()\n','receipt':'            caption = (\n                f"💳 رسید'}[e]
        moved=g if e!='phone' else ''.join('    '+l for l in g.splitlines(True))
        name=e+'_late';EXPECT[name]=(e,'later','composite later payment reached SQL/invoice/file/forward')
        yield name,edit(edit(ref,fn,g,''),fn,late,moved+late)
        yield v('reason',"'composite_unsupported'","'unsupported'",reason='explicit later payment composite reason')
        yield v('strict_legacy',"_p['service_kind']=='composite'","_p['service_kind'] in ('legacy','composite')",'legacy','permitted payment remains allowed')
        yield v('strict_missing',base.REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'",'None','permitted payment remains allowed')
        yield v('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):",'unrelated','permitted payment remains allowed')
        prefix=' '*(12 if e=='receipt' else 8)
        yield v('strict_nonfixed',g,prefix+"if req['supply_model'] != 'fixed_product':\n"+prefix+"    raise ValueError('composite_unsupported')\n"+g,'nonfixed','permitted payment remains allowed')
    changes=[
        ('choose_sql_target','choose','req["id"], "awaiting_payment", payment_method=method','2, "awaiting_payment", payment_method=method','exact selected payment method SQL'),
        ('choose_sql_method','choose','"awaiting_payment", payment_method=method','"awaiting_payment", payment_method="card"','exact selected payment method SQL'),
        ('choose_invoice_amount','choose','amount = int(req["price_toman"] or 0)','amount = int(req["price_toman"] or 0)+1','exact tenant requester kind rid amount label phone'),
        ('choose_invoice_owner','choose','tenant_id, call.from_user.id, key, "reseller_request"','tenant_id, 6102, key, "reseller_request"','exact tenant requester kind rid amount label phone'),
        ('choose_invoice_target','choose','key, "reseller_request", req["id"], amount','key, "reseller_request", 2, amount','exact tenant requester kind rid amount label phone'),
        ('choose_invoice_kind','choose','key, "reseller_request", req["id"], amount','key, "order", req["id"], amount','exact tenant requester kind rid amount label phone'),
        ('choose_invoice_tenant','choose','tenant_id, call.from_user.id, key, "reseller_request"','"other-tenant", call.from_user.id, key, "reseller_request"','exact tenant requester kind rid amount label phone'),
        ('choose_invoice_label','choose','label = f"هزینه نمایندگی #{req[\'id\']}"','label = "wrong label"','exact tenant requester kind rid amount label phone'),
        ('phone_value','phone','customer_phone=phone','customer_phone="00000000000"','exact tenant requester kind rid amount label phone'),
        ('phone_amount','phone','int(req["price_toman"]), label','int(req["price_toman"])+1, label','exact tenant requester kind rid amount label phone'),
        ('phone_owner','phone','tenant_id, message.from_user.id, key','tenant_id, 6102, key','exact tenant requester kind rid amount label phone'),
        ('phone_target','phone','"reseller_request", req["id"], int','"reseller_request", 2, int','exact tenant requester kind rid amount label phone'),
        ('phone_clear','phone','            await state.clear()\n            await message.answer("💠','            await state.get_data()\n            await message.answer("💠','phone clear follows invoice'),
        ('receipt_file','receipt','req["id"], file_id, receipt_type','req["id"], "wrong-file", receipt_type','exact selected receipt file/type target'),
        ('receipt_type','receipt','req["id"], file_id, receipt_type','req["id"], file_id, "document"','exact selected receipt file/type target'),
        ('receipt_target','receipt','db.set_reseller_request_receipt, req["id"],','db.set_reseller_request_receipt, 2,','exact selected receipt file/type target'),
        ('receipt_recipient','receipt','bot, admin_id, file_id, receipt_type, caption,','bot, 6102, file_id, receipt_type, caption,','exact receipt recipient payload'),
        ('receipt_controls','receipt','kb.reseller_request_payment_review_kb(req["id"])','kb.reseller_request_payment_review_kb(2)','exact selected receipt controls'),
    ]
    for name,e,a,b,reason in changes:
        fn=next(f for n,f,_ in FUN if n==e);EXPECT[name]=(e,'legacy',reason);yield name,edit(ref,fn,a,b)
    fn='reseller_request_payment_phone';line='            await state.clear()\n'
    x=edit(ref,fn,line,'');anchor='            inv = await custom_gateway_payment.create_invoice_for('
    EXPECT['phone_clear_order']=('phone','legacy','old FSM retained during invoice creation')
    yield 'phone_clear_order',edit(x,fn,anchor,line+anchor)
    fn='reseller_request_receipt_catch';line='            (await asyncio.to_thread(db.set_reseller_request_receipt, req["id"], file_id, receipt_type))\n'
    x=edit(ref,fn,line,'');anchor='            await message.answer("✅ رسید شما برای بررسی ارسال شد.'
    EXPECT['receipt_status_order']=('receipt','legacy','receipt status persisted before forwarding')
    yield 'receipt_status_order',edit(x,fn,anchor,line+anchor)
