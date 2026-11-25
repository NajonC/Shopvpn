"""R22 menu admission before rendering, real SQL/keyboard; no SQL changes."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050-R-P12/variants.py'
s=importlib.util.spec_from_file_location('menu_lm',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
SOURCES=['handlers_admin.py'];edit=m.edit;REQUEST=m.REQUEST;FN='cb_admin_reseller_requests_menu'
G='''            _all_requests = requests
            _allowed = []
            _excluded = False
            for req in requests:
'''+m.guard(indent=16).replace("                    await call.answer('composite_unsupported', show_alert=True)\n                    return\n","                    _excluded = True\n                    continue\n")+'''                _allowed.append(req)
            requests = _allowed
            if _excluded:
                await call.answer('composite_unsupported', show_alert=True)
'''
# guard(indent=16) places refusal at24 spaces; match exactly below.
G=G.replace("                        await call.answer('composite_unsupported', show_alert=True)\n                        return\n","                        _excluded = True\n                        continue\n")
ANCHOR='            requests = (await asyncio.to_thread(db.list_open_reseller_requests))\n'

def variants(source):
 ref=edit(source,FN,ANCHOR,ANCHOR+G)
 yield 'reference',ref
 def v(name,old,new):return 'menu_'+name,edit(ref,FN,old,new)
 yield v('omit',G,'')
 yield v('request_omit',REQUEST,'False')
 line=next(l for l in G.splitlines(True) if '_ids +=' in l)
 yield v('later_omit',line,'')
 yield 'menu_late',edit(edit(ref,FN,G,''),FN,'            await call.answer()\n',G+'            await call.answer()\n')
 yield v('reason',"'composite_unsupported'","'unsupported'")
 yield v('strict_legacy',REQUEST,"'service_kind' in req.keys() and req['service_kind'] in ('legacy','composite')")
 yield v('strict_missing',REQUEST,"'service_kind' not in req.keys() or req['service_kind'] is None or req['service_kind']=='composite'")
 yield v('strict_unrelated','if _request_composite or _product_composite:',"if _request_composite or _product_composite or any('service_kind' in _p.keys() and _p['service_kind']=='composite' for _p in db.get_all_products()):")
 yield v('keyboard_unfiltered','kb.reseller_requests_open_kb(requests)','kb.reseller_requests_open_kb(_all_requests)')
 yield v('keyboard_target','kb.reseller_requests_open_kb(requests)',"kb.reseller_requests_open_kb([dict(r, id=999) for r in requests])")
 yield v('count',"{len(requests)} مورد", "{len(requests)+1} مورد")
 yield v('volume_omit','                _allowed.append(req)','                if req["supply_model"] == "fixed_product": _allowed.append(req)')
 yield v('recipient','            await replace_admin_view(\n','            call.message.chat = type(call.message.chat)(6102)\n            await replace_admin_view(\n')
 yield v('message_identity','            await replace_admin_view(\n','            call.message.message_id += 1\n            await replace_admin_view(\n')
 yield 'menu_acknowledge_order',edit(edit(ref,FN,'            await call.answer()\n',''),FN,'            await replace_admin_view(\n','            await call.answer()\n            await replace_admin_view(\n')
