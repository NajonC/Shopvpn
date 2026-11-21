"""P01 source-only reference/mutations; reuse accepted P04 admission dependency."""
import importlib.util
from pathlib import Path
p=Path(__file__).resolve().parent.parent/'T050ku-kv/variants.py'
sp=importlib.util.spec_from_file_location('accepted_p04',p);p04=importlib.util.module_from_spec(sp);sp.loader.exec_module(p04)
edit=p04.edit
SOURCES=['admin_panel/server.py','handlers_admin.py']
PATCH='api_edit_reseller';INITIAL='_provision_reseller_tier'

def guard(ids):
    return '''    if body.supply_model == "fixed_product":
        for _pid in '''+ids+''':
            _product = db.get_product(_pid)
            if _product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite':
                raise HTTPException(403, 'composite_unsupported')
'''
PATCH_G=guard('[pid for pid, qty in normalized]')
INITIAL_G=guard('[item["product_id"] for item in fixed_items]')

def web_variants(web):
    base=edit(web,p04.WEB,'    owner_id = req["user_id"]\n',p04.WEB_GUARD+'    owner_id = req["user_id"]\n')
    base=edit(base,PATCH,'    if body.owner_name is not None:\n',PATCH_G+'    if body.owner_name is not None:\n')
    create='    request_id = (await asyncio.to_thread(\n'
    base=edit(base,INITIAL,create,INITIAL_G+create)
    yield 'reference',base
    for fn,g,prefix in [(PATCH,PATCH_G,'C01'),(INITIAL,INITIAL_G,'C02')]:
        def v(name,old,new):return prefix+'_'+name,edit(base,fn,old,new)
        yield v('omit',g,'')
        x=edit(base,fn,g,'')
        if prefix=='C01':
            anchor='        db.update_user_profile(tg_id, first_name=body.owner_name)\n'
        else:
            anchor='        int(body.wants_web_panel), int(body.wants_miniapp), tier["code"],\n    ))\n'
        yield prefix+'_late',edit(x,fn,anchor,anchor+g)
        yield v('reason',"'composite_unsupported'","'unsupported'")
        for marker in ['legacy','missing']:
            predicate="'service_kind' not in _product.keys()" if marker=='missing' else "'service_kind' in _product.keys() and _product['service_kind'] == 'legacy'"
            yield v('strict_'+marker,"_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'","_product and (("+predicate+") or ('service_kind' in _product.keys() and _product['service_kind'] == 'composite'))")
        global_pred='any("service_kind" in _r.keys() and _r["service_kind"] == "composite" for _r in (db.get_product(_p["id"]) for _p in db.get_all_products()))'
        yield v('strict_unrelated',"_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite'",'('+global_pred+") or (_product and 'service_kind' in _product.keys() and _product['service_kind'] == 'composite')")
        yield v('primary_only',g,g.replace('[pid for pid, qty in normalized]','[normalized[0][0]]').replace('[item["product_id"] for item in fixed_items]','[fixed_items[0]["product_id"]]'))
    def patch(name,old,new):return 'C01_'+name,edit(base,PATCH,old,new)
    yield patch('wrong_owner','db.adjust_reseller_product_credit(tg_id, pid,','db.adjust_reseller_product_credit(6102, pid,')
    yield patch('wrong_product','db.adjust_reseller_product_credit(tg_id, pid,','db.adjust_reseller_product_credit(tg_id, 2,')
    yield patch('wrong_delta','pid, target - current,','pid, target - current + 1,')
    yield patch('wrong_admin','admin_id=admin["id"]','admin_id=1')
    yield patch('wrong_reason','reason="تنظیم چندمحصولی نمایندگی از پنل مدیریت"','reason="wrong synthetic reason"')
    yield patch('wrong_profile','first_name=body.owner_name','first_name="Wrong owner"')
    yield patch('wrong_status','db.set_reseller_status(tg_id, body.enabled)','db.set_reseller_status(tg_id, True)')
    yield patch('wrong_panel','db.set_reseller_panel(tg_id, body.panel_server_id)','db.set_reseller_panel(tg_id, None)')
    yield patch('wrong_model_product','normalized[0][0] if normalized else None','normalized[-1][0] if normalized else None')
    yield patch('wrong_audit_actor','db.log_admin_action(admin["id"],','db.log_admin_action(1,')
    yield patch('wrong_audit_target','"reseller", tg_id)','"reseller", 6102)')
    audit=next(line+'\n' for line in base.splitlines() if line.startswith('    db.log_admin_action(admin["id"], "reseller_level2_edit"'))
    x=edit(base,PATCH,audit,'')
    yield 'C01_audit_before_credit',edit(x,PATCH,'    if body.owner_name is not None:\n',audit+'    if body.owner_name is not None:\n')
    def initial(name,old,new):return 'C02_'+name,edit(base,INITIAL,old,new)
    yield initial('wrong_request_owner','db.create_reseller_request, tg_id,','db.create_reseller_request, 6102,')
    yield initial('wrong_request_primary','body.supply_model, body.supply_product_id, body.supply_qty, body.bot_choice,','body.supply_model, 3, body.supply_qty, body.bot_choice,')
    yield initial('wrong_request_quantity','body.supply_model, body.supply_product_id, body.supply_qty, body.bot_choice,','body.supply_model, body.supply_product_id, 5, body.bot_choice,')
    yield initial('wrong_encoded_list','_json.dumps(fixed_items, separators=', '_json.dumps(fixed_items[:1], separators=')
    # Change reviewer on the dedicated status write only; duplicate occurrences
    # include unrelated branches, so anchor the exact status call.
    status='''            db.set_reseller_request_status, request_id, "awaiting_bot_info",
            reviewed_by=admin["id"], panel_server_id=body.panel_server_id,'''
    yield initial('wrong_reviewer',status,status.replace('admin["id"]','1'))
    yield initial('wrong_panel',status,status.replace('body.panel_server_id','None'))
    fsm='        _set_main_bot_fsm_state(tg_id, "ResellerRequestFlow:waiting_bot_token", {"resreq_request_id": request_id})\n'
    yield initial('wrong_fsm_request',fsm,fsm.replace(': request_id',': 1'))
    yield initial('wrong_fsm_owner',fsm,fsm.replace('(tg_id,','(6102,'))
    # Select only the dedicated notification, leaving unrelated model branches.
    notice='''        await notify_user(
            tg_id,
            (f"✅ سطح نمایندگی شما توسط مدیریت به {tier_label} تغییر کرد!\\n\\n" if is_change
             else f"✅ شما توسط مدیریت به‌عنوان نماینده‌ی سطح {tier_label} انتخاب شدید!\\n\\n")
            + "برای تکمیل، توکن بات نماینده‌ی خودتان را ارسال کنید (همانی که از @BotFather گرفته‌اید):",
        )
'''
    yield initial('wrong_recipient',notice,notice.replace('            tg_id,','            6102,'))
    x=edit(base,INITIAL,fsm,'');yield 'C02_notice_before_fsm',edit(x,INITIAL,notice,notice+fsm)
    # Move real audit ahead of create with an existing decoy ID bound, keeping
    # executable valid source; intended persisted-at-audit existence must fail.
    node_start=base.index('    request_id = (await asyncio.to_thread(',base.index('async def '+INITIAL))
    node_end=base.index('\n\n    if body.bot_choice == "dedicated":',node_start)
    block=base[node_start:node_end];cut=block.index('    (await asyncio.to_thread(db.log_admin_action,')
    create_block=block[:cut];audit_block=block[cut:]
    yield initial('audit_before_request',block,'    request_id = 1\n'+audit_block+'\n'+create_block)


def variants(web,tg):
    tgref=edit(tg,p04.TG,'            owner_id = req["user_id"]\n',p04.TG_GUARD+'            owner_id = req["user_id"]\n')
    for name,changed_web in web_variants(web):yield name,changed_web,tgref
