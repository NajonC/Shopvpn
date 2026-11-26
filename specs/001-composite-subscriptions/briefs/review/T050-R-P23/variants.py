"""R37/R38 scratch reference: prior admitted dependencies plus independent C bindings."""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def load(name,rel):
    s=importlib.util.spec_from_file_location(name,ROOT/rel);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
j=load('transfer_dependency','T050j/verify.py');k=load('renewal_dependency','T050k/verify.py');base=load('scoped_edit','T050-R-P05/variants.py')
edit=base.edit;SOURCES=['miniapp/server.py'];EXPECT={}
ENTRIES={'transfer':'api_custom_config_transfer','plans':'api_custom_config_renewal_full_plans','checkout':'api_custom_config_renew_full'}
REASON='Composite selected custom transfer/renewal is unsupported'
TYPED='''    if operation in {'api_custom_config_transfer','api_custom_config_renewal_full_plans','api_custom_config_renew_full'}:
        _selected = db.get_custom_config_owned(int(request.path_params['custom_config_id']),user_id)
        _typed_pid = _selected['product_id'] if _selected is not None and 'product_id' in _selected.keys() else None
        _typed = db.get_custom_config_product(_typed_pid) if _typed_pid is not None else None
        if _typed is not None and 'service_kind' in _typed.keys() and _typed['service_kind']=='composite':
            raise HTTPException(403,'Composite selected custom transfer/renewal is unsupported')
'''
PRED="_typed is not None and 'service_kind' in _typed.keys() and _typed['service_kind']=='composite'"
RET='    return tg_user["id"], tenant.db, tenant\n'

def variants(source):
    EXPECT.clear()
    ref=edit(source,'get_verified_user','def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):','async def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):')
    ref=edit(ref,'get_verified_user','    tg_user = result["user"]\n','    tg_user = result["user"]\n'+j.GUARD+k.GUARD+TYPED)
    yield 'reference',ref
    for op,fn in ENTRIES.items():
        def emit(name,s,mode='composite',reason='selected custom transfer/renewal crossed auth/SQL/publication boundary'):
            key=op+'_'+name;EXPECT[key]=(op,mode,reason);return key,s
        partial=TYPED.replace('if operation in {','if operation != '+repr(fn)+' and operation in {')
        yield emit('omit',edit(ref,'get_verified_user',TYPED,partial))
        late=TYPED.replace('if operation in {','if operation == '+repr(fn)+' and operation in {')
        changed=edit(ref,'get_verified_user',TYPED,partial);yield emit('postupsert',edit(changed,'get_verified_user',RET,late+RET))
        changed=TYPED.replace("raise HTTPException(403,'"+REASON+"')","raise HTTPException(403,('Unsupported selected service' if operation == "+repr(fn)+" else '"+REASON+"'))")
        yield emit('reason',edit(ref,'get_verified_user',TYPED,changed),reason='explicit selected transfer/renewal reason')
        for mode,pred in [('legacy',"_typed is not None and 'service_kind' in _typed.keys() and _typed['service_kind']=='legacy'"),('absent',"_typed is not None and 'service_kind' not in _typed.keys()"),('null_product','_typed_pid is None')]:
            changed=TYPED.replace(PRED,'('+PRED+') or (operation == '+repr(fn)+' and ('+pred+'))')
            yield emit('strict_'+mode,edit(ref,'get_verified_user',TYPED,changed),mode,'permitted selected transfer/renewal remains allowed')
        changed=TYPED.replace('db.get_custom_config_product(_typed_pid)','(db.get_product(_typed_pid) if operation == '+repr(fn)+' else db.get_custom_config_product(_typed_pid))')
        name,s=emit('wrong_namespace',edit(ref,'get_verified_user',TYPED,changed),'collision','permitted selected transfer/renewal remains allowed');EXPECT[name]=[EXPECT[name],(op,'composite','selected custom transfer/renewal crossed auth/SQL/publication boundary')];yield name,s
        for name,old,new in [('selected_ID',"int(request.path_params['custom_config_id']),user_id","int(request.path_params['custom_config_id'])+1,user_id"),('selected_owner',"int(request.path_params['custom_config_id']),user_id","int(request.path_params['custom_config_id']),user_id+1")]:
            changed=TYPED.replace('db.get_custom_config_owned('+old+')','(db.get_custom_config_owned('+new+') if operation == '+repr(fn)+' else db.get_custom_config_owned('+old+'))')
            yield emit(name,edit(ref,'get_verified_user',TYPED,changed))
        changed=TYPED.replace("_typed = db.get_custom_config_product(_typed_pid) if _typed_pid is not None else None","_typed = next((db.get_custom_config_product(c['product_id']) for c in db.get_custom_configs_for_user(user_id) if c['id'] != _selected['id'] and c['product_id'] is not None),None) if operation == "+repr(fn)+" else (db.get_custom_config_product(_typed_pid) if _typed_pid is not None else None)")
        yield emit('unrelated',edit(ref,'get_verified_user',TYPED,changed),'unrelated','permitted selected transfer/renewal remains allowed')
        if op in ('transfer','checkout'):
            effect="            db.transfer_custom_config(_selected['id'],user_id,(await request.json())['target_telegram_id'])\n" if op=='transfer' else '            db.add_wallet_credit(user_id,-1)\n'
            early='        if operation == '+repr(fn)+' and '+PRED+':\n'+effect
            changed=TYPED.replace('        if '+PRED+':\n',early+'        if '+PRED+':\n')
            yield emit('effect_before_guard',edit(ref,'get_verified_user',TYPED,changed))
    def emit(op,name,s,reason,mode='legacy'):
        key=op+'_'+name;EXPECT[key]=(op,mode,reason);return key,s
    fn=ENTRIES['transfer'];call='db.transfer_custom_config(cc["id"], tg_id, target_id)'
    for name,old,new in [('row','cc["id"]','cc["id"]+1'),('actor','tg_id','tg_id+1'),('recipient','target_id','target_id+1')]:
        yield emit('transfer',name,edit(ref,fn,call,call.replace(old,new)),'sibling owner/history retained' if name=='row' else 'permitted selected transfer/renewal remains allowed' if name=='actor' else 'exact selected transfer ID/actor/recipient')
    history='    db.add_custom_config_history(cc["id"], "transfer", f"از {tg_id} به {target_id}")\n'
    for name,old,new in [('history_ID','cc["id"]','cc["id"]+1'),('history_detail','{target_id}','{target_id+1}')]:
        yield emit('transfer',name,edit(ref,fn,history,history.replace(old,new)),'sibling owner/history retained' if name=='history_ID' else 'history observes exact committed transfer')
    moved=edit(ref,fn,history,'');yield emit('transfer','history_before_transfer',edit(moved,fn,'    ok = '+call,history+'    ok = '+call),'transfer then history then recipient publication')
    moved=edit(ref,fn,history,'');yield emit('transfer','notice_before_history',edit(moved,fn,'    return {"status": "ok"}',history+'    return {"status": "ok"}'),'transfer then history then recipient publication')
    for name,old,new in [('notice_recipient','"chat_id": target_id','"chat_id": target_id+1'),('notice_tenant','{tenant.bot_token}','{tenant.bot_token}wrong'),('notice_text','«{label}»','«wrong»')]:
        yield emit('transfer',name,edit(ref,fn,old,new),'exact tenant recipient notification after history')
    yield emit('transfer','response',edit(ref,fn,'return {"status": "ok"}','return {"status": "wrong"}'),'exact transfer response and retained fields/history')
    fn=ENTRIES['plans']
    for name,old,new in [('price','"price": final_price','"price": final_price+1'),('volume','"volume_gb": p["auto_provision_volume_gb"]','"volume_gb": p["auto_provision_volume_gb"]+1'),('days','"duration_days": p["duration_days"]','"duration_days": p["duration_days"]+1'),('ID','"id": p["id"]','"id": p["id"]+1'),('server','p["provision_server_id"] == cc["panel_server_id"]','p["provision_server_id"] != cc["panel_server_id"]'),('inactive',' and p["is_active"]',''),('nonauto','p["is_auto_provision"] and ','')]:
        yield emit('plans',name,edit(ref,fn,old,new),'exact active auto plans on selected server')
    fn=ENTRIES['checkout'];create='''    order_id = db.create_renewal_order(
        tg_id, "custom", cc["id"], "full", add_volume, add_days, price, wallet_used,
    )
'''
    for name,old,new in [('target','cc["id"]','cc["id"]+1'),('actor','tg_id','tg_id+1'),('kind','"custom"','"config"'),('mode','"full"','"volume"'),('volume','add_volume','add_volume+1'),('days','add_days','add_days+1'),('price','price','price+1'),('wallet','wallet_used','wallet_used+1')]:
        yield emit('checkout',name,edit(ref,fn,create,create.replace(old,new)),'exact persisted selected renewal order')
    debit='        db.add_wallet_credit(tg_id, -wallet_used)'
    for name,old,new in [('debit_actor','tg_id','tg_id+1'),('debit_sign','-wallet_used','wallet_used'),('debit_amount','-wallet_used','-wallet_used+1')]:
        yield emit('checkout',name,edit(ref,fn,debit,debit.replace(old,new)),'other owner wallet retained' if name=='debit_actor' else 'exact actor and min wallet debit before order')
    block='    if wallet_used > 0:\n'+debit+'\n';moved=edit(ref,fn,block,'');yield emit('checkout','order_before_debit',edit(moved,fn,create,create+block),'wallet debit precedes selected order checkout')
    # Same publication call once, moved before the selected order is persisted.
    a='_payment_flags(db, order["final_price"], None, tenant=tenant)';moved=edit(ref,fn,a,'_early_flags');moved=edit(moved,fn,create,'    _early_flags = _payment_flags(db, price-wallet_used, None, tenant=tenant)\n'+create)
    yield emit('checkout','publication_before_order',moved,'wallet debit precedes selected order checkout')
    for name,old,new in [('min_wallet','min(wallet_credit, price)','wallet_credit'),('no_wallet','min(wallet_credit, price)','0')]:
        yield emit('checkout',name,edit(ref,fn,old,new),'exact persisted selected renewal order','excess_wallet' if name=='min_wallet' else 'legacy')
