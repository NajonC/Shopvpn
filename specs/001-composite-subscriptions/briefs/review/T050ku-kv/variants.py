"""Scratch-only admission reference. Existing legacy decoder stays byte-identical."""
import ast
SOURCES=['admin_panel/server.py','handlers_admin.py','database.py']
WEB='_finalize_no_bot_reseller_request_web'
TG='_finalize_no_bot_reseller_request'

def edit(source,function,old,new):
    ns=[n for n in ast.walk(ast.parse(source)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==function]
    assert len(ns)==1,function
    n=ns[0];lines=source.splitlines(True);body=''.join(lines[n.lineno-1:n.end_lineno])
    assert body.count(old)==1,(function,old,body.count(old))
    return ''.join(lines[:n.lineno-1])+body.replace(old,new,1)+''.join(lines[n.end_lineno:])

# raw_decode is admission-only: inspect stored selectors without changing the
# legacy decoder, request text or fulfillment's primary-only fallback.
WEB_GUARD='''    if req["supply_model"] == "fixed_product":
        import json as _admission_json
        _admission_ids = [req["supply_product_id"]] if req["supply_product_id"] else []
        _text = req["request_text"] or ""
        _marker = "[[RESSELLER_SUPPLY_ITEMS:"
        if _marker in _text:
            _payload = _text.split(_marker, 1)[1]
            _raw_items, _end = _admission_json.JSONDecoder().raw_decode(_payload)
            _admission_ids += [int(_item["product_id"]) for _item in _raw_items]
        for _pid in _admission_ids:
            _product = db.get_product(_pid)
            if _product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite':
                raise HTTPException(403, 'composite_unsupported')
'''
TG_GUARD='''            if req["supply_model"] == "fixed_product" and req["supply_product_id"]:
                _product = db.get_product(req["supply_product_id"])
                if _product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite':
                    await bot.send_message(req["user_id"], 'composite_unsupported')
                    return
'''

def caller_variants(web,tg):
    ref=[edit(web,WEB,'    owner_id = req["user_id"]\n',WEB_GUARD+'    owner_id = req["user_id"]\n'),edit(tg,TG,'            owner_id = req["user_id"]\n',TG_GUARD+'            owner_id = req["user_id"]\n')]
    yield 'reference',*ref
    for i,(fn,g,indent,prefix) in enumerate([(WEB,WEB_GUARD,'    ','C05'),(TG,TG_GUARD,'            ','C09')]):
        def v(name,old,new):
            x=ref.copy();x[i]=edit(x[i],fn,old,new);return (prefix+'_'+name,*x)
        yield v('omit',g,'')
        # Place admission immediately after the first actual registration call.
        original=ref[i];without=edit(original,fn,g,'')
        needle=indent+'        owner_name, db_path, has_live_bot=0,\n'+indent+'    ))\n'
        assert needle in without
        x=ref.copy();x[i]=edit(without,fn,needle,needle+''.join('    '+line if line.strip() else line for line in g.splitlines(True)))
        yield prefix+'_late_registration',*x
        yield v('reason',"'composite_unsupported'","'unsupported'")
        for marker in ('legacy','missing'):
            predicate="'service_kind' not in _product.keys()" if marker=='missing' else "'service_kind' in _product.keys() and _product['service_kind'] == 'legacy'"
            yield v('strict_'+marker,"'service_kind' in _product.keys() and _product['service_kind'] == 'composite'",'('+predicate+") or ('service_kind' in _product.keys() and _product['service_kind'] == 'composite')")
        condition='any("service_kind" in _r.keys() and _r["service_kind"] == "composite" for _r in (db.get_product(_p["id"]) for _p in db.get_all_products()))'
        yield v('strict_unrelated',"_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'", "("+condition+") or (_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite')")
        yield v('wrong_panel','db.set_reseller_panel, owner_id, req["panel_server_id"]','db.set_reseller_panel, owner_id, None')
        yield v('wrong_completion_owner','db.complete_reseller_request, req["id"], owner_id','db.complete_reseller_request, req["id"], 6102')
        yield v('wrong_registration_flag','owner_name, db_path, has_live_bot=0','owner_name, db_path, has_live_bot=1')
        yield v('wrong_interface_setting','db.set_reseller_miniapp_enabled, reseller_bot_id, bool(req["wants_miniapp"])','db.set_reseller_miniapp_enabled, reseller_bot_id, False')
        # Independent attribution mutations; all alternate owners/products/admins
        # exist. Test assertion observes successful real SQL, never HTTP500.
        yield v('wrong_owner','owner_id, req["supply_product_id"], req["supply_qty"]' if i else 'owner_id, item["product_id"], item["quantity"]','6102, req["supply_product_id"], req["supply_qty"]' if i else '6102, item["product_id"], item["quantity"]')
        yield v('wrong_quantity','req["supply_qty"],\n' if i else 'item["quantity"],\n','5,\n')
        # Both fixed and volume reason occurrences are the same business mechanism;
        # mutate fixed credit only, retaining volume control as a reference case.
        old='reason=f"تخصیص خودکار پس از تایید درخواست نمایندگی #{req[\'id\']}'+(' (پنل وب)' if i==0 else '')+'",'
        # edit() enforces a unique anchor: include admin+reason fixed block.
        anchor='db.set_reseller_product_credit,'
        start=ref[i].index(anchor,ref[i].index('async def '+fn))
        end=ref[i].index('))',start)
        block=ref[i][start:end]
        for name,changed in [('wrong_admin',block.replace('admin_id=req["reviewed_by"]','admin_id=1')),('wrong_reason',block.replace(old,'reason="wrong synthetic reason",')),('wrong_product',block.replace('item["product_id"]' if i==0 else 'req["supply_product_id"]','2'))]:
            assert changed!=block
            yield v(name,block,changed)
        # Completion ahead of grant must fail persisted credit-at-completion,
        # even though the eventual final SQL would otherwise look correct.
        completion=indent+'(await asyncio.to_thread(db.complete_reseller_request, req["id"], owner_id))\n'
        x=edit(ref[i],fn,completion,'')
        anchor=indent+'if req["supply_model"] == "fixed_product"'+(' and req["supply_product_id"] and req["supply_qty"]:' if i else ':')+'\n'
        # the reference admission guard has different conditional suffix for tg;
        # web matching twice is avoided by selecting the grant's following line.
        anchor+=indent+'    '+('(await asyncio.to_thread(\n' if i else 'items = _decode_reseller_supply_items(req.get("request_text") if hasattr(req, "get") else req["request_text"])\n')
        x=edit(x,fn,anchor,completion+anchor)
        y=ref.copy();y[i]=x;yield prefix+'_complete_before_credit',*y
        if i==0:
            notice='    await notify_user(owner_id, f"✅ نمایندگی شما تکمیل شد.\\n🧩 رابط: {interface_label}{note}{web_panel_note}")\n'
            # Literal source line selected instead of reconstructing translated text.
            notice=next(line+'\n' for line in ref[i].splitlines() if line.startswith('    await notify_user(owner_id,'))
            x=edit(ref[i],fn,completion,'')
            x=edit(x,fn,notice,notice+completion)
            yield v('wrong_recipient','await notify_user(owner_id,','await notify_user(6102,')
        else:
            anchor='            try:\n                for a in (await asyncio.to_thread(db.list_admins_with_roles)):'
            x=edit(ref[i],fn,completion,'')
            x=edit(x,fn,anchor,completion+anchor)
            yield v('wrong_recipient','await bot.send_message(\n                    owner_id,','await bot.send_message(\n                    6102,')
        y=ref.copy();y[i]=x;yield prefix+'_notice_before_complete',*y
    # Checking primary alone must fail the second-position stored payload case.
    yield 'C05_primary_only',edit(ref[0],WEB,'            _admission_ids += [int(_item["product_id"]) for _item in _raw_items]\n',''),ref[1]


def variants(web,tg,database):
    for name,*texts in caller_variants(web,tg):yield name,*texts,database
    reference=next(caller_variants(web,tg))[1:]
    old='            conn.execute(\n                "INSERT INTO reseller_credit_log (user_id, delta_gb, reason, admin_id) VALUES (?, ?, ?, ?)",\n                (reseller_id, 0, reason or f"تنظیم موجودی اولیه محصول #{product_id}: {qty}", admin_id),\n            )\n'
    yield 'shared_fixed_credit_log_omitted',*reference,edit(database,'set_reseller_product_credit',old,'')
