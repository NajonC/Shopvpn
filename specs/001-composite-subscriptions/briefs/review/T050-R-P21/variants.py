"""R33/R34 executable selected B/C reference and independent mutations, scratch only."""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
s=importlib.util.spec_from_file_location('read_dependency',ROOT/'T050i/verify.py');old=importlib.util.module_from_spec(s);s.loader.exec_module(old)
s=importlib.util.spec_from_file_location('source_edit',ROOT/'T050-R-P05/variants.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
edit=base.edit;SOURCES=['miniapp/server.py'];EXPECT={}
ENTRIES={'orders':'api_orders','sub_bank':'api_sub_info','sub_custom':'api_sub_info','customs':'api_custom_configs','expiring':'api_expiring','history':'api_custom_config_history'}
# Reuse the accepted pre-auth metadata selectors, adding only the independently
# omitted actual bank rows and custom-product association. Other bindings remain.
BANK_ORDERS='''        if operation == "api_orders":
            for _order in orders:
                _bank = db.get_order_configs(_order['id']) if _order['status'] == 'approved' else []
                if not _bank and _order['config_id']:
                    _cfg = db.get_config_by_id(_order['config_id'])
                    _bank = [_cfg] if _cfg else []
                records.extend(c for c in _bank if c['assigned_user_id'] == user_id)
'''
BANK_SUB='''        if operation == "api_sub_info":
            for _order in orders:
                _bank = db.get_order_configs(_order['id']) if _order['status'] == 'approved' else []
                if not _bank and _order['config_id']:
                    _cfg = db.get_config_by_id(_order['config_id'])
                    _bank = [_cfg] if _cfg else []
                records.extend(c for c in _bank if c['assigned_user_id'] == user_id and c['link'] == link)
'''
CUSTOM='''        if operation in {"api_custom_configs", "api_sub_info", "api_expiring", "api_custom_config_history"}:
            for _custom in customs:
                _pid = _custom['product_id'] if 'product_id' in _custom.keys() else None
                _cp = db.get_custom_config_product(_pid) if _pid is not None else None
                if _cp is not None:
                    records.append(_cp)
'''
EXTRA=BANK_ORDERS+BANK_SUB+CUSTOM
GUARD=old.GUARD.replace('        for record in records:\n',EXTRA+'        for record in records:\n')
U='    tg_user = result["user"]\n';RET='    return tg_user["id"], tenant.db, tenant\n'
def variants(server):
    EXPECT.clear()
    ref=edit(server,'get_verified_user','def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):','async def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):')
    ref=edit(ref,'get_verified_user',U,U+GUARD)
    yield 'reference',ref
    # Mutations each disable only the newly missing binding. Old downstream and
    # unrelated selectors remain operational, so cannot mask independent binding.
    for entry,fn in ENTRIES.items():
        def emit(name,source,mode='composite',reason='selected composite read crossed auth/history/fetch/export boundary'):
            key=entry+'_'+name;EXPECT[key]=(entry,mode,reason);return key,source
        bypass=GUARD.replace(EXTRA,'        if operation != '+repr(fn)+':\n'+''.join('    '+x if x.strip() else x for x in EXTRA.splitlines(True)))
        # sub-info has two selectors in the same HTTP binding: omit independently.
        if entry=='sub_bank':bypass=GUARD.replace(BANK_SUB,'')
        if entry=='sub_custom':bypass=GUARD.replace(CUSTOM,CUSTOM.replace('"api_sub_info", ',''))
        yield emit('omit',edit(ref,'get_verified_user',GUARD,bypass))
        cond="    if operation == "+repr(fn)+":\n"
        noextras=GUARD.replace(EXTRA,'        if operation != '+repr(fn)+':\n'+''.join('    '+x if x.strip() else x for x in EXTRA.splitlines(True)))
        # Same403, with the real auth upsert already committed and observable.
        source=edit(ref,'get_verified_user',GUARD,noextras)
        late=cond+''.join('    '+x if x.strip() else x for x in GUARD.splitlines(True))
        yield emit('postupsert',edit(source,'get_verified_user',RET,late+RET))
        # Only reason changes for this caller, never bypasses independent auth.
        changed=GUARD.replace('"'+old.REASON+'"','("Unsupported retrieval" if operation == '+repr(fn)+' else "'+old.REASON+'")')
        yield emit('reason',edit(ref,'get_verified_user',GUARD,changed),reason='explicit selected composite read reason')
        for mode,predicate in [('legacy',"'service_kind' in record.keys() and record['service_kind']=='legacy'"),('absent',"'service_kind' not in record.keys()")]:
            changed=GUARD.replace(old.PRED,'('+old.PRED+') or (operation == '+repr(fn)+' and ('+predicate+'))')
            yield emit('strict_'+mode,edit(ref,'get_verified_user',GUARD,changed),mode,'permitted selected read remains allowed')
    # Typed lookup is not ordinary catalog/order lookup; numeric collision/null
    # controls pin permissive behavior in each independent C selection.
    for entry in ('sub_custom','customs','expiring','history'):
        fn=ENTRIES[entry]
        source=edit(ref,'get_verified_user',CUSTOM,CUSTOM.replace('db.get_custom_config_product(_pid)',"(db.get_product(_pid) if operation == "+repr(fn)+" else db.get_custom_config_product(_pid))"))
        EXPECT[entry+'_wrong_namespace']=(entry,'collision','permitted selected read remains allowed');yield entry+'_wrong_namespace',source
        changed=GUARD.replace(EXTRA,EXTRA+'        if operation == '+repr(fn)+" and any(c['product_id'] is None for c in customs):\n            raise HTTPException(403, '"+old.REASON+"')\n")
        EXPECT[entry+'_reject_null']=(entry,'null_product','permitted selected read remains allowed');yield entry+'_reject_null',edit(ref,'get_verified_user',GUARD,changed)
    for entry in ('sub_bank','sub_custom'):
        fn=ENTRIES[entry]
        if entry=='sub_bank':
            changed=GUARD.replace(BANK_SUB,BANK_SUB.replace("c['assigned_user_id'] == user_id and c['link'] == link","c['assigned_user_id'] == user_id").replace('for _order in orders:', 'for _order in all_orders:'))
        else:changed=GUARD.replace('customs = [c for c in all_customs if c["subscription_url"] == link]','customs = all_customs')
        EXPECT[entry+'_unrelated']=(entry,'unrelated','permitted selected read remains allowed');yield entry+'_unrelated',edit(ref,'get_verified_user',GUARD,changed)
    changed=GUARD.replace('customs = [c for c in all_customs if any(r["product_id"] is None and r["config_id"] == c["id"] and r["link"] == c["subscription_url"] for r in rows)]','customs = all_customs')
    EXPECT['expiring_unrelated']=('expiring','unrelated','permitted selected read remains allowed');yield 'expiring_unrelated',edit(ref,'get_verified_user',GUARD,changed)
    changed=GUARD.replace('r["product_id"] is None and r["config_id"] == c["id"]','r["product_id"] is not None and r["config_id"] == c["id"]')
    EXPECT['expiring_null_projection']=('expiring','composite','selected composite read crossed auth/history/fetch/export boundary');yield 'expiring_null_projection',edit(ref,'get_verified_user',GUARD,changed)
    # First fetch independently crosses otherwise intact admission for each URL
    # selection, exposing a premature allowed-sibling fetch in a refused set.
    for entry in ('sub_bank','sub_custom','expiring'):
        fn=ENTRIES[entry];prefix='        if operation == '+repr(fn)+":\n            await fetch_sub_info('https://sub.example.invalid/premature')\n"
        EXPECT[entry+'_fetch_before_guard']=(entry,'composite','selected composite read crossed auth/history/fetch/export boundary');yield entry+'_fetch_before_guard',edit(ref,'get_verified_user',GUARD,GUARD.replace('        for record in records:\n',prefix+'        for record in records:\n'))
    changes=[('orders','bank_link','"link": (None if cfg_disabled else (cfg["link"] if cfg else None)),','"link": None,','exact selected bank export'),('orders','bank_ids','config_ids = [c["id"] for c in items]','config_ids = [c["id"]+1 for c in items]','exact selected bank export'),('customs','custom_url','"subscription_url": c["subscription_url"]','"subscription_url": "wrong"','exact selected custom export'),('customs','custom_id','"id": c["id"]','"id": c["id"]+1','exact selected custom export'),('expiring','expiry_url','"link": r["link"]','"link": "wrong"','exact selected eligible custom expiry export'),('history','history_id','db.get_custom_config_history(cc["id"])','db.get_custom_config_history(cc["id"]+1)','exact selected owned history')]
    for entry,name,a,b,reason in changes:
        EXPECT[name]=(entry,'legacy',reason);yield name,edit(ref,ENTRIES[entry],a,b)
    for entry in ('sub_bank','sub_custom'):
        EXPECT[entry+'_wrong_fetch']=(entry,'legacy','exact requested owned URL result');yield entry+'_wrong_fetch',edit(ref,'api_sub_info','info = await fetch_sub_info(link)','info = await fetch_sub_info("https://sub.example.invalid/sibling")')
        EXPECT[entry+'_duplicate_fetch']=(entry,'legacy','fetch exactly selected URL once after admission');yield entry+'_duplicate_fetch',edit(ref,'api_sub_info','info = await fetch_sub_info(link)','info = await fetch_sub_info(link)\n    await fetch_sub_info(link)')

_raw_variants=variants
def variants(server):
    generated=list(_raw_variants(server));seen={};merged=[]
    for name,source in generated:
        if source in seen:
            first=seen[source]
            prior=EXPECT[first];prior=prior if isinstance(prior,list) else [prior]
            value=EXPECT.pop(name)
            EXPECT[first]=prior+([value] if not isinstance(value,list) else value)
        else:
            seen[source]=name;merged.append((name,source))
    yield from merged
