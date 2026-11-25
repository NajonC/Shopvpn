"""R35/R36 independent typed service admission and exact real route mutations."""
import importlib.util
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
s=importlib.util.spec_from_file_location('mutation_dependency',ROOT/'T050j/verify.py');old=importlib.util.module_from_spec(s);s.loader.exec_module(old)
s=importlib.util.spec_from_file_location('source_edit',ROOT/'T050-R-P05/variants.py');base=importlib.util.module_from_spec(s);s.loader.exec_module(base)
edit=base.edit;SOURCES=['miniapp/server.py'];EXPECT={}
ENTRIES={'toggle':'api_custom_config_toggle','rename':'api_custom_config_rename','auto-renew':'api_custom_config_auto_renew','delete':'api_delete_custom_config','cut-access':'api_custom_config_cut_access'}
EXTRA='''        if operation in {'api_custom_config_toggle','api_custom_config_rename','api_custom_config_auto_renew','api_delete_custom_config','api_custom_config_cut_access'}:
            _typed_customs = [custom] if custom else []
            for _selected_custom in _typed_customs:
                _pid = _selected_custom['product_id'] if 'product_id' in _selected_custom.keys() else None
                _cp = db.get_custom_config_product(_pid) if _pid is not None else None
                if _cp is not None:
                    records.append(_cp)
'''
GUARD=old.GUARD.replace('        for record in records:\n',EXTRA+'        for record in records:\n');U='    tg_user = result["user"]\n';RET='    return tg_user["id"], tenant.db, tenant\n'
PERSIST={'toggle':'    db.set_custom_config_enabled(cc["id"], tg_id, new_enabled)','rename':'    db.rename_custom_config(cc["id"], tg_id, new_label, panel_username)','auto-renew':'    db.set_custom_config_auto_renew(cc["id"], tg_id, body.enabled)','delete':'    db.delete_owned_custom_config(custom_config_id, tg_id)','cut-access':'        db.update_custom_config_subscription_url(cc["id"], result.subscription_url)'}
HISTORY={'toggle':'    db.add_custom_config_history(cc["id"], "toggle", "فعال شد" if new_enabled else "غیرفعال شد")','rename':'    db.add_custom_config_history(cc["id"], "rename", f"{current_label} ← {new_label} ({note})")','auto-renew':'    db.add_custom_config_history(cc["id"], "auto_renew_toggle", "فعال شد" if body.enabled else "غیرفعال شد")','cut-access':'    db.add_custom_config_history(cc["id"], "cut_access", "دسترسی قطع و لینک جدید صادر شد")'}
def variants(server):
    EXPECT.clear();ref=edit(server,'get_verified_user','def get_verified_user(x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):','async def get_verified_user(request: Request, x_init_data: str = Header(...), tenant: Tenant = Depends(get_tenant)):');ref=edit(ref,'get_verified_user',U,U+GUARD);yield 'reference',ref
    for op,fn in ENTRIES.items():
        def emit(name,source,mode='composite',reason='selected custom product mutation crossed auth/provider/SQL/history boundary'):
            key=op+'_'+name;EXPECT[key]=(op,mode,reason);return key,source
        extras=EXTRA.replace("if operation in {",'if operation != '+repr(fn)+' and operation in {');partial=GUARD.replace(EXTRA,extras)
        yield emit('omit',edit(ref,'get_verified_user',GUARD,partial))
        changed=edit(ref,'get_verified_user',GUARD,partial);late='    if operation == '+repr(fn)+':\n'+''.join('    '+x if x.strip() else x for x in GUARD.splitlines(True));yield emit('postupsert',edit(changed,'get_verified_user',RET,late+RET))
        changed=GUARD.replace('"'+old.REASON+'"','("Unsupported mutation" if operation == '+repr(fn)+' else "'+old.REASON+'")');yield emit('reason',edit(ref,'get_verified_user',GUARD,changed),reason='explicit selected custom mutation reason')
        for mode,pred in [('legacy',"'service_kind' in record.keys() and record['service_kind']=='legacy'"),('absent',"'service_kind' not in record.keys()")]:
            changed=GUARD.replace(old.PRED,'('+old.PRED+') or (operation == '+repr(fn)+' and ('+pred+'))');yield emit('strict_'+mode,edit(ref,'get_verified_user',GUARD,changed),mode,'permitted selected mutation remains allowed')
        changed=GUARD.replace('db.get_custom_config_product(_pid)',"(db.get_product(_pid) if operation == "+repr(fn)+" else db.get_custom_config_product(_pid))");name,source=emit('wrong_namespace',edit(ref,'get_verified_user',GUARD,changed),'collision','permitted selected mutation remains allowed');EXPECT[name]=[EXPECT[name],(op,'composite','selected custom product mutation crossed auth/provider/SQL/history boundary')];yield name,source
        changed=GUARD.replace(EXTRA,EXTRA+'        if operation == '+repr(fn)+" and custom and custom['product_id'] is None:\n            raise HTTPException(403, '"+old.REASON+"')\n");yield emit('reject_null',edit(ref,'get_verified_user',GUARD,changed),'null_product','permitted selected mutation remains allowed')
        changed=GUARD.replace('_typed_customs = [custom] if custom else []',"_typed_customs = list(db.get_custom_configs_for_user(user_id)) if operation == "+repr(fn)+" else ([custom] if custom else [])");yield emit('unrelated',edit(ref,'get_verified_user',GUARD,changed),'unrelated','permitted selected mutation remains allowed')
        for name,arg in [('wrong_selected_ID','custom_id+1, user_id'),('wrong_selected_owner','custom_id, user_id+1')]:
            changed=GUARD.replace('db.get_custom_config_owned(custom_id, user_id)',"db.get_custom_config_owned("+arg+") if operation == "+repr(fn)+" else db.get_custom_config_owned(custom_id, user_id)")
            # Keep conditional-expression precedence inside the existing None guard.
            changed=changed.replace('custom = db.get_custom_config_owned','custom = db.get_custom_config_owned',1)
            yield emit(name,edit(ref,'get_verified_user',GUARD,changed))
        if op=='auto-renew':effect="            db.set_custom_config_auto_renew(custom['id'],user_id,True)\n"
        else:
            method={'toggle':"set_enabled(custom['username'],False)",'rename':"rename_user(custom['username'],'renamed_service')",'delete':"delete_user(custom['username'])",'cut-access':"revoke_credentials(custom['username'])"}[op];effect="            _provider = get_provider(db.get_panel_server(custom['panel_server_id']))\n            await _provider."+method+'\n'
        early='        if operation == '+repr(fn)+" and custom and _cp is not None and 'service_kind' in _cp.keys() and _cp['service_kind']=='composite':\n"+effect;changed=GUARD.replace('        for record in records:\n',early+'        for record in records:\n');yield emit('effect_before_guard',edit(ref,'get_verified_user',GUARD,changed))
        persist=PERSIST[op]
        for label,a,b,reason in [('local_owner','tg_id','tg_id+1','exact selected owned deletion after remote' if op=='delete' else 'exact selected local user/ID/value after provider'),('local_ID','custom_config_id' if op=='delete' else 'cc["id"]',('custom_config_id+1' if op=='delete' else 'cc["id"]+1'),'unrelated sibling owner/history/URL unchanged')]:
            if op=='cut-access' and label=='local_owner':continue # URL setter's real interface has no owner arg.
            yield emit(label,edit(ref,fn,persist,persist.replace(a,b)), 'legacy',reason)
        if op!='auto-renew':
            call={'toggle':'await provider.set_enabled(cc["username"], new_enabled)','rename':'await provider.rename_user(cc["username"], new_label)','delete':'await provider.delete_user(cc_row["username"])','cut-access':'await provider.revoke_credentials(cc["username"])'}[op]
            yield emit('remote_username',edit(ref,fn,call,call.replace('cc_row["username"]' if op=='delete' else 'cc["username"]','"wrong_user"')),'legacy','exact selected provider username/state/name before persistence')
            line='        server = db.get_panel_server(cc_row["panel_server_id"])' if op=='delete' else '    server = db.get_panel_server(cc["panel_server_id"]) if cc["panel_server_id"] else None'
            yield emit('server',edit(ref,fn,line,line.replace('cc_row["panel_server_id"]' if op=='delete' else 'cc["panel_server_id"]',('cc_row["panel_server_id"]+1' if op=='delete' else 'cc["panel_server_id"]+1'))),'legacy','exact selected provider/server before local write')
        if op in HISTORY:
            history=HISTORY[op]
            changed=edit(ref,fn,history+'\n','')
            if op=='cut-access':changed=edit(changed,fn,'    if result.subscription_url:\n',history+'\n    if result.subscription_url:\n')
            else:changed=edit(changed,fn,persist,history+'\n'+persist)
            yield emit('history_before_state',changed,'legacy','selected persistence precedes selected history')
            yield emit('history_ID',edit(ref,fn,history,history.replace('cc["id"]','cc["id"]+1')),'legacy','unrelated sibling owner/history/URL unchanged')
            yield emit('history_event',edit(ref,fn,history,history.replace('"'+{'auto-renew':'auto_renew_toggle','cut-access':'cut_access'}.get(op,op)+'"','"wrong_event"')),'legacy','history sees selected persisted state and exact event/detail')
        if op in ('toggle','rename'):
            # Move the same real persistence call before provider dispatch. Both
            # operations still happen once; remote-time state/trace detects it.
            changed=edit(ref,fn,persist+'\n','');anchor='    try:\n' if op=='toggle' else '    if server and server["is_active"]:\n';changed=edit(changed,fn,anchor,persist+'\n'+anchor);yield emit('state_before_provider',changed,'legacy','exact selected provider/server before local write')
        elif op=='delete':
            changed=edit(ref,fn,persist+'\n','');changed=edit(changed,fn,'    if cc_row["panel_server_id"]:\n',persist+'\n    if cc_row["panel_server_id"]:\n');yield emit('local_before_remote',changed,'legacy','exact selected provider/server before local write')
    for op,a,b in [('toggle','await provider.set_enabled(cc["username"], new_enabled)','await provider.set_enabled(cc["username"], not new_enabled)'),('rename','await provider.rename_user(cc["username"], new_label)','await provider.rename_user(cc["username"], "wrong_label")')]:
        EXPECT[op+'_remote_value']=(op,'legacy','exact selected provider username/state/name before persistence');yield op+'_remote_value',edit(ref,ENTRIES[op],a,b)
    EXPECT['auto-renew_wrong_enabled']=('auto-renew','legacy','exact selected local user/ID/value after provider');yield 'auto-renew_wrong_enabled',edit(ref,ENTRIES['auto-renew'],PERSIST['auto-renew'],PERSIST['auto-renew'].replace('body.enabled','not body.enabled'))
    EXPECT['cut-access_wrong_URL']=('cut-access','legacy','exact selected local user/ID/value after provider');yield 'cut-access_wrong_URL',edit(ref,ENTRIES['cut-access'],PERSIST['cut-access'],PERSIST['cut-access'].replace('result.subscription_url','"https://sub.example.invalid/wrong"'))
    for op in ('toggle','rename','auto-renew','cut-access'):
        fn=ENTRIES[op];field={'toggle':'enabled','rename':'display_name','auto-renew':'auto_renew','cut-access':'subscription_url'}[op];a='"'+field+'": '+{'toggle':'new_enabled','rename':'new_label','auto-renew':'body.enabled','cut-access':'result.subscription_url'}[op]
        EXPECT[op+'_response']=(op,'legacy','exact selected local final state/history/response');yield op+'_response',edit(ref,fn,a,'"'+field+'": "wrong"')
    # Preserve the existing bounded delete best-effort and rename display-only
    # fallback; these source variants produce deliberate HTTP responses, no500.
    fn=ENTRIES['delete'];anchor='            except Exception:\n';EXPECT['delete_wrong_error_bound']=('delete','remote_error','permitted selected mutation remains allowed');yield 'delete_wrong_error_bound',edit(ref,fn,anchor,anchor+'                raise HTTPException(502, "synthetic remote failure")\n')
    fn=ENTRIES['rename'];a='        except PanelError:\n            pass';EXPECT['rename_wrong_error_bound']=('rename','remote_error','permitted selected mutation remains allowed');yield 'rename_wrong_error_bound',edit(ref,fn,a,'        except PanelError:\n            raise HTTPException(502, "synthetic remote failure")')
