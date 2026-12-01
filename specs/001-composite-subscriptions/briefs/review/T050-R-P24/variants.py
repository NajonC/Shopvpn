"""R39 scratch-only per-owner-web-caller typed association, identities and ordering."""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
s=importlib.util.spec_from_file_location('web_dependency',ROOT/'T050kr-ks/variants.py');old=importlib.util.module_from_spec(s);s.loader.exec_module(old)
s=importlib.util.spec_from_file_location('scoped_web_edit',ROOT/'T050-R-P05/variants.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
edit=base.edit;SOURCES=['admin_panel/server.py'];EXPECT={}
ENTRIES={'delete':'api_admin_custom_config_delete','transfer':'api_admin_custom_config_transfer'}
BIND='''    _typed_pid = cc['product_id'] if 'product_id' in cc.keys() else None
    _typed = db.get_custom_config_product(_typed_pid) if _typed_pid is not None else None
    if _typed is not None and 'service_kind' in _typed.keys() and _typed['service_kind']=='composite':
        raise HTTPException(403,'composite selected custom web decision unsupported')
'''
PRED="_typed is not None and 'service_kind' in _typed.keys() and _typed['service_kind']=='composite'"
GUARD='    _b69_custom_admit(cc)\n'

def variants(source):
    EXPECT.clear();ref=list(old.variants(source))[0][1]
    for fn in ENTRIES.values():ref=edit(ref,fn,GUARD,GUARD+BIND)
    yield 'reference',ref
    def emit(op,name,text,reason='selected custom web decision crossed provider/owned SQL/history/audit/schedule boundary',mode='composite'):
        key=op+'_'+name;EXPECT[key]=(op,mode,reason);return key,text
    for op,fn in ENTRIES.items():
        yield emit(op,'omit',edit(ref,fn,BIND,''))
        yield emit(op,'reason',edit(ref,fn,'composite selected custom web decision unsupported','Unsupported selected service'),'explicit selected web decision refusal')
        for mode,pred in [('legacy',"_typed is not None and 'service_kind' in _typed.keys() and _typed['service_kind']=='legacy'"),('absent',"_typed is not None and 'service_kind' not in _typed.keys()"),('null_product','_typed_pid is None')]:
            yield emit(op,'strict_'+mode,edit(ref,fn,PRED,'('+PRED+') or ('+pred+')'),'permitted selected web decision remains allowed',mode)
        changed=edit(ref,fn,'db.get_custom_config_product(_typed_pid)','db.get_product(_typed_pid)')
        name,text=emit(op,'wrong_namespace',changed,'permitted selected web decision remains allowed','collision');EXPECT[name]=[EXPECT[name],(op,'composite','selected custom web decision crossed provider/owned SQL/history/audit/schedule boundary')];yield name,text
        # Keep the already guarding downstream helper unchanged while breaking
        # the caller admission before the first real effect.
        if op=='delete':effect="        _p = get_provider(db.get_panel_server(cc['panel_server_id']))\n        await _p.delete_user(cc['username'])\n"
        else:effect="        db.transfer_custom_config(cc['id'],cc['user_id'],body.target_telegram_id)\n"
        yield emit(op,'effect_before_guard',edit(ref,fn,BIND,BIND.replace('    if '+PRED+':\n','    if '+PRED+':\n'+effect)))
        bind=BIND.replace("_typed = db.get_custom_config_product(_typed_pid) if _typed_pid is not None else None","_typed = next((db.get_custom_config_product(c['product_id']) for c in db.get_custom_configs_for_user(cc['user_id']) if c['id']!=cc['id'] and c['product_id'] is not None),None)")
        yield emit(op,'unrelated',edit(ref,fn,BIND,bind),'permitted selected web decision remains allowed','unrelated')
        for label,oldexpr,newexpr in [('selected_ID',"cc['product_id']","(db.get_custom_config_by_id(cc['id']+1)['product_id'])"),('selected_owner',"cc['product_id']","(db.get_custom_config_owned(cc['id'],cc['user_id']+1) or {}).get('product_id')")]:
            yield emit(op,label,edit(ref,fn,BIND,BIND.replace(oldexpr,newexpr)))
    # Relevant exact positive effects are finite mutations of actual source.
    changes={
    'delete':[
        ('provider_server','db.get_panel_server, cc["panel_server_id"]','db.get_panel_server, cc["panel_server_id"]+1','web exact selected provider server and username before local removal'),
        ('username','await provider.delete_user(cc["username"])','await provider.delete_user("wrong")','web exact selected provider server and username before local removal'),
        ('local_ID','db.delete_owned_custom_config, custom_config_id, cc["user_id"]','db.delete_owned_custom_config, custom_config_id+1, cc["user_id"]','web sibling owner fields and history retained'),
        ('local_owner','db.delete_owned_custom_config, custom_config_id, cc["user_id"]','db.delete_owned_custom_config, custom_config_id, cc["user_id"]+1','web exact selected owned deletion'),
        ('audit_actor','db.log_admin_action, admin["id"]','db.log_admin_action, admin["id"]+1','web audit observes selected local deletion'),
        ('audit_action','"custom_config_delete_admin"','"wrong"','web audit observes selected local deletion'),
        ('audit_owner','"user", cc["user_id"]','"user", cc["user_id"]+1','web audit observes selected local deletion')],
    'transfer':[
        ('local_ID','db.transfer_custom_config, cc["id"], from_user_id, target_id','db.transfer_custom_config, cc["id"]+1, from_user_id, target_id','web sibling owner fields and history retained'),
        ('local_owner','db.transfer_custom_config, cc["id"], from_user_id, target_id','db.transfer_custom_config, cc["id"], from_user_id+1, target_id','permitted selected web decision remains allowed'),
        ('target','db.transfer_custom_config, cc["id"], from_user_id, target_id','db.transfer_custom_config, cc["id"], from_user_id, target_id+1','web exact selected transfer ID owner and valid recipient'),
        ('history_ID','db.add_custom_config_history, cc["id"], "transfer"','db.add_custom_config_history, cc["id"]+1, "transfer"','web sibling owner fields and history retained'),
        ('history_detail','f"از {from_user_id} به {target_id} (پنل وب - {admin[\'username\']})"','"wrong"','web history observes committed exact transfer'),
        ('audit_actor','db.log_admin_action, admin["id"]','db.log_admin_action, admin["id"]+1','web attributed audit observes selected transfer history'),
        ('audit_owner','"user", from_user_id','"user", from_user_id+1','web attributed audit observes selected transfer history'),
        ('recipient','await notify_user(target_id,','await notify_user(target_id+1,','web exact recipient scheduling after history'),
        ('text','f"📦 یک کانفیگ («{label}») از طرف مدیریت','f"📦 یک کانفیگ («wrong») از طرف مدیریت','web exact recipient scheduling after history')]}
    for op,items in changes.items():
        for name,a,b,reason in items:yield emit(op,name,edit(ref,ENTRIES[op],a,b),reason,'legacy')
    # Move whole real statements; all calls still happen exactly once.
    for op,fn in ENTRIES.items():
        def statement(s,head):
            n=next(n for n in __import__('ast').walk(__import__('ast').parse(s)) if isinstance(n,(__import__('ast').FunctionDef,__import__('ast').AsyncFunctionDef)) and n.name==fn)
            body=s.splitlines(keepends=True);hits=[x for x in n.body if ''.join(body[x.lineno-1:x.end_lineno]).startswith(head)];assert len(hits)==1,(fn,head)
            x=hits[0];return ''.join(body[x.lineno-1:x.end_lineno])
        audit=statement(ref,'    (await asyncio.to_thread(db.log_admin_action,')
        anchor='    (await asyncio.to_thread(db.delete_owned_custom_config' if op=='delete' else '    ok = (await asyncio.to_thread(db.transfer_custom_config'
        changed=edit(ref,fn,audit,'');prefix='    label = cc["display_name"] or cc["username"]\n' if op=='transfer' else ''
        yield emit(op,'audit_before_local',edit(changed,fn,anchor,prefix+audit+anchor),'web delete remote then owned local then audit' if op=='delete' else 'web transfer owned SQL then history then audit then scheduled notification','legacy')
        if op=='delete':
            local=statement(ref,'    (await asyncio.to_thread(db.delete_owned_custom_config')
            changed=edit(ref,fn,local,'');yield emit(op,'local_before_remote',edit(changed,fn,'    if cc["panel_server_id"]:',local+'    if cc["panel_server_id"]:'),'web delete remote then owned local then audit','legacy')
        else:
            history=statement(ref,'    (await asyncio.to_thread(db.add_custom_config_history,')
            changed=edit(ref,fn,history,'');yield emit(op,'audit_before_history',edit(changed,fn,audit,audit+history),'web transfer owned SQL then history then audit then scheduled notification','legacy')
            notice=statement(ref,'    await notify_user(')
            changed=edit(ref,fn,notice,'');yield emit(op,'schedule_before_audit',edit(changed,fn,audit,notice+audit),'web transfer owned SQL then history then audit then scheduled notification','legacy')
            changed=edit(ref,fn,history,'');yield emit(op,'history_before_transfer',edit(changed,fn,'    ok = (await asyncio.to_thread(db.transfer_custom_config',history+'    ok = (await asyncio.to_thread(db.transfer_custom_config'),'web transfer owned SQL then history then audit then scheduled notification','legacy')
