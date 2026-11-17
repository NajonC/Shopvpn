"""Scratch-only fixed supply caller admission and legacy effect variants."""
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location('segments',Path(__file__).resolve().parent.parent/'T050jr-js/variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
replace=mod.replace
SOURCES=['handlers_user.py']
def variants(source):
    ref=source;guards={}
    menu="        inventory = [r for r in inventory if not ('service_kind' in r.keys() and r['service_kind'] == 'composite')]\n"
    ref=replace(ref,'reseller_panel_open','        fixed = [dict(x)',menu+'        fixed = [dict(x)');guards['reseller_panel_open']=menu
    pick="        if item is not None and 'service_kind' in item.keys() and item['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
    ref=replace(ref,'cb_reseller_fixed_product','        if not item or',pick+'        if not item or');guards['cb_reseller_fixed_product']=pick
    for fn,anchor in [('cb_reseller_fixed_random_username','        # همان پنلی'),('reseller_fixed_product_username','        # پنل واقعی')]:
        guard="        selected = await asyncio.to_thread(reseller_backend.get_product, product_id)\n        if selected is not None and 'service_kind' in selected.keys() and selected['service_kind'] == 'composite':\n            raise ValueError('composite_unsupported')\n"
        ref=replace(ref,fn,anchor,guard+anchor);guards[fn]=guard
    yield 'reference',ref
    for fn,guard in guards.items():
        yield 'missing_'+fn,replace(ref,fn,guard,'')
        strict=guard.replace("== 'composite'","!= 'composite'")
        if fn=='reseller_panel_open':strict="        inventory = [r for r in inventory if 'service_kind' in r.keys() and r['service_kind'] != 'composite']\n"
        yield 'overstrict_'+fn,replace(ref,fn,guard,strict)
    yield 'late_pick',replace(replace(ref,'cb_reseller_fixed_product',pick,''),'cb_reseller_fixed_product','        await call.answer()\n',pick+'        await call.answer()\n')
    for fn in ['cb_reseller_fixed_random_username','reseller_fixed_product_username']:
        guard=guards[fn]
        late=replace(ref,fn,guard,'');a,b,body=mod.segment(late,fn)
        line=next(x for x in body.splitlines(True) if 'result=' in x.replace(' ','') and 'provision_reseller_fixed_product' in x)
        late=replace(late,fn,line,line+''.join('    '+x+'\n' for x in guard.splitlines()))
        yield 'late_'+fn,late
        for label,old,new in [
            ('owner','provision_reseller_fixed_product(reseller_backend, call.from_user.id, product_id, 1' if fn.startswith('cb_') else 'provision_reseller_fixed_product(reseller_backend, message.from_user.id, product_id, 1','provision_reseller_fixed_product(reseller_backend, 1002, product_id, 1'),
            ('quantity','product_id, 1, username_prefix','product_id, 2, username_prefix'),
            ('record_owner','db.add_custom_config, call.from_user.id' if fn.startswith('cb_') else 'db.add_custom_config, message.from_user.id','db.add_custom_config, 1002'),
            ('volume','result["volume_gb"], result["duration_days"]','8, result["duration_days"]'),
            ('duration','result["duration_days"], result["subscription_url"]','12, result["subscription_url"]'),
            ('link','result["subscription_url"], source="reseller"',"'https://wrong.example.invalid', source=\"reseller\""),
            ('no_refund','reseller_backend.grant_reseller_product_credit,','reseller_backend.get_reseller_product_credit,'),
            ('delivery',"result['subscription_url']","'https://wrong.example.invalid'"),
            ('no_delete','provider.delete_user(result["username"])','asyncio.sleep(0)'),
            ('no_clear','await state.clear()','await state.get_data()'),
        ]:
            # state.clear occurs in multiple outcome branches; mutate them together intentionally.
            if label=='no_clear':
                a,b,body=mod.segment(ref,fn);assert body.count(old)>=2;changed=ref[:a]+body.replace(old,new)+ref[b:]
            elif label=='no_refund':
                # preserve callable interface while removing credit effect.
                old='await asyncio.to_thread(reseller_backend.grant_reseller_product_credit,'
                a,b,body=mod.segment(ref,fn);start=body.index('            await asyncio.to_thread(reseller_backend.grant_reseller_product_credit,');end=body.index('\n',start)
                changed=ref[:a]+body[:start]+'            pass'+body[end:]+ref[b:]
            else:changed=replace(ref,fn,old,new)
            yield label+'_'+fn,changed
