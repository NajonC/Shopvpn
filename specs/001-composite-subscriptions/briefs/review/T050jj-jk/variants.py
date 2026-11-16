"""Minimal isolation-only reference; no composite catalog/checkout implementation."""
SOURCES=['handlers_user.py']
FUNCTIONS=['_open_product_from_deeplink','cb_product','_cb_qty_change','cb_enter_code','process_discount_code','_apply_pending_discount']
def segment(s,name):
    a=s.index('    async def '+name+'(')
    # A next function or decorator terminates the body.
    import re
    m=re.search(r'\n    (?:async def |@router\.)',s[a+1:]);b=a+1+m.start() if m else len(s)
    return a,b,s[a:b]
def variants(source):
    guards={}
    ref=source
    for name in FUNCTIONS:
        a,b,body=segment(ref,name)
        # Read the selected record before any legacy action. Extra read for callers
        # without a product local is reference-only admission, not query evidence.
        if name=='cb_enter_code':anchor='        await state.update_data(';expr='int(product_id)'
        elif name=='_apply_pending_discount':anchor='        data = await state.get_data()';expr='product_id'
        else:anchor='        stock = ';expr='product_id'
        guard=f"        selected = (await asyncio.to_thread(db.get_product, {expr}))\n        if selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
        assert body.count(anchor)==1
        body=body.replace(anchor,guard+anchor);ref=ref[:a]+body+ref[b:];guards[name]=guard
    yield 'reference',ref
    for name,guard in guards.items():
        assert ref.count(guard)>=1
        a,b,body=segment(ref,name)
        yield 'missing_'+name,ref[:a]+body.replace(guard,'')+ref[b:]
        yield 'overstrict_'+name,ref[:a]+body.replace("selected['service_kind'] == 'composite'","selected['service_kind'] != 'composite'")+ref[b:]
    for name,fn,old,new in [
        ('quantity_direction','_cb_qty_change','quantity + delta * step','quantity - delta * step'),
        ('pending_amount','_apply_pending_discount','discount_amount=discount_amount','discount_amount=discount_amount+1'),
        ('manual_amount','process_discount_code','discount_amount=discount_amount','discount_amount=discount_amount+1'),
        ('manual_retains_pending','process_discount_code','pending_discount_code_id=None','pending_discount_code_id=123'),
        ('manual_state','process_discount_code','await state.set_state(None)','await state.set_state("wrong")'),
        ('entry_product','cb_enter_code','discount_product_id=int(product_id)','discount_product_id=int(product_id)+1'),
    ]:
        a,b,body=segment(ref,fn);assert body.count(old)==1,(name,body.count(old))
        yield name,ref[:a]+body.replace(old,new)+ref[b:]
