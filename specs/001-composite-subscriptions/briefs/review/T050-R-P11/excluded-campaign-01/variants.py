"""R16/R17 admission-only scratch reference; real callers, SQL and decoders retained."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050la-lb/variants.py'
s=importlib.util.spec_from_file_location('web_decisions',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
SOURCES=m.SOURCES
edit=m.edit
REQUEST="'service_kind' in req.keys() and req['service_kind'] == 'composite'"
G='''    if req['supply_model'] == 'fixed_product':
        import json as _selector_json
        _ids = [req['supply_product_id']] if req['supply_product_id'] else []
        _text = req['request_text'] or ''
        if '[[RESSELLER_SUPPLY_ITEMS:' in _text:
            _raw, _end = _selector_json.JSONDecoder().raw_decode(_text.split('[[RESSELLER_SUPPLY_ITEMS:',1)[1])
            _ids += [int(_item['product_id']) for _item in _raw]
        _request_composite = '''+REQUEST+'''
        _product_composite = any(_p and 'service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in (db.get_product(_id) for _id in _ids))
        if _request_composite or _product_composite:
            raise HTTPException(403, 'composite_unsupported')
'''
def variants(web):
    old=list(m.variants(web));ref=old[0][1]
    for _,fn,_,_ in m.FUNCTIONS:ref=edit(ref,fn,m.GUARD,G)
    yield 'reference',ref
    for _,fn,call,action in m.FUNCTIONS:
        def v(name,old,new):return action+'_'+name,edit(ref,fn,old,new)
        yield v('omit',G,'')
        yield v('request_omit',REQUEST,'False')
        yield v('later_omit',"            _ids += [int(_item['product_id']) for _item in _raw]\n",'')
        x=edit(ref,fn,G,'');anchor='    (await asyncio.to_thread(db.log_admin_action, \n'
        yield action+'_late',edit(x,fn,anchor,G+anchor)
        yield v('reason_request',"'composite_unsupported'","('unsupported' if _request_composite else 'composite_unsupported')")
        yield v('reason_later',"'composite_unsupported'","('unsupported' if _product_composite else 'composite_unsupported')")
        yield v('strict_legacy',REQUEST,"'service_kind' in req.keys() and req['service_kind'] in ('legacy','composite')")
        yield v('strict_missing',REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'")
        yield v('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):")
        yield v('strict_nonfixed',G,"    if req['supply_model'] != 'fixed_product':\n        raise HTTPException(403, 'composite_unsupported')\n"+G)
    # Unchanged exact arguments, audit, FSM and publication mechanisms from C03/C16.
    for name,text in old[1:]:
        kind=name.split('_',1)[1]
        if kind in ('omit','late','reason') or kind.startswith('strict_'):continue
        for _,fn,_,_ in m.FUNCTIONS:text=edit(text,fn,m.GUARD,G)
        yield name,text
