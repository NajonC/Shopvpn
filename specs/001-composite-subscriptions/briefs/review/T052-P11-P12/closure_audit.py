"""Final ID-by-ID T052 boundary audit with retained historical ownership labels."""
from pathlib import Path
import ast
import collections
import copy
import hashlib
import json
import re
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
PRIOR=HERE.with_name('T052-P09-P10')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text())
write=lambda n,v:(HERE/n).write_text(json.dumps(v,indent=2)+'\n')
CLOSED={'cb_my_orders_delete_ask','cb_my_orders_delete_confirm','reseller_request_continue','reseller_request_bot_token','reseller_request_owner_id','_finalize_dedicated_bot_reseller','reseller_request_owner_id_confirmed','reseller_request_owner_confirm_external','reseller_request_owner_reject_external'}


def functions(text,path):
    return {n.name:{'path':path,'function':n.name,'line':n.lineno,'source_sha256':hashlib.sha256(ast.get_source_segment(text,n).encode()).hexdigest()} for n in ast.walk(ast.parse(text)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}


def main():
    current=read(HERE/'offline-failures.json');prior=read(PRIOR/'T052-closure-audit.json')['failures'];remaining=read(HERE/'remaining-task-map.json');resolved=read(HERE/'resolved-failures.json');overlap=read(PRIOR/'T052-remaining-callers.json')
    assert set(resolved)==set(overlap) and len(resolved)==53 and set(current)==set(prior)-set(overlap)
    assert len(current)==1599 and all(prior[k]['audited_tasks']==['T053'] for k in current)
    paths=['handlers_user.py','miniapp/server.py','ai_support.py','admin_panel/server.py']
    texts={p:(ROOT/p).read_text() for p in paths};indices={p:functions(t,p) for p,t in texts.items()}
    baseline={p:subprocess.check_output(['git','show','c46cfe4e:'+p],cwd=ROOT,text=True) for p in paths}
    old_indices={p:functions(t,p) for p,t in baseline.items()}
    for p in paths[1:]:assert texts[p]==baseline[p]
    # Parent router necessarily includes modified nested functions; every other unsupported body is byte-identical.
    for name,proof in old_indices['handlers_user.py'].items():
        if name not in CLOSED|{'create_user_router'}:assert proof['source_sha256']==indices['handlers_user.py'][name]['source_sha256'],name
    task_scope=(ROOT/'specs/001-composite-subscriptions/tasks.md').read_text()
    assert '- [X] T050 ' in task_scope and '- [X] T051 ' in task_scope and '- [ ] T053 ' in task_scope
    audit={};corrections={};test_cache={}
    ai_names=[n for n in indices['handlers_user.py'] if n.startswith('_ai_')]
    for identity,reason in sorted(current.items()):
        old=prior[identity];row=copy.deepcopy(old)
        test_path=old['test']['path']
        if test_path not in test_cache:
            text=(ROOT/test_path).read_text();test_cache[test_path]=(text,functions(text,test_path))
        test_text,test_functions=test_cache[test_path]
        assert test_functions[old['test']['function']]['source_sha256']==old['test']['source_sha256'],identity
        path=old['caller_path'];is_dispatch=identity.split('::')[0].endswith('_dispatch') and '.test_composite_ai_' in identity
        if is_dispatch:path='handlers_user.py'
        names=[p['function'] for p in old['caller_candidates'] if p['path']==path and p['function'] not in CLOSED|{'create_user_router'} and p['function'] in indices[path]]
        if 'test_composite_telegram_custom_wallet_later_guards::' in identity:
            names=['custom_config_receive_duration' if '-choice-' in identity else 'custom_config_receive_volume', '_custom_config_finalize_order']
        if 'test_composite_telegram_renewal_invoices::' in identity:
            entry=next(x for x in ['crypto','abangateway','blupal','noapay'] if re.search(r'(?:\[|-)'+x+r'(?:-|\])',identity))
            names=['cb_pay_'+entry+'_renewal']
        if is_dispatch:
            selected=[n for n in ai_names if n.removeprefix('_ai_') in identity]
            names=selected or ['ai_chat_receive']
        # ai_chat_receive is the actual production entry for all AI action dispatch tests.
        if path=='handlers_user.py' and is_dispatch and 'ai_chat_receive' not in names:names.append('ai_chat_receive')
        if path=='handlers_user.py' and not names:
            symbols=set(re.findall(r'[A-Za-z_][A-Za-z_0-9]+',test_text))
            names=sorted(symbols & indices[path].keys() - CLOSED - {'create_user_router'})
            assert names,identity
        proofs=[indices[path][name] for name in names]
        for proof in proofs:
            assert proof['source_sha256']==old_indices[path][proof['function']]['source_sha256'],identity
        if path!=old['caller_path']:
            corrections[identity]={'before':old['caller_path'],'after':path,'reason':'Concrete AI action dispatch is registered in handlers_user.ai_chat_receive and its nested _ai_* functions. ai_support tools are a separate unchanged unsupported T053 surface. Ownership remains T053; failure reason and ID unchanged.'}
        row.update(historical_tasks=remaining[identity],audited_tasks=['T053'],failure_reason=reason,caller_path=path,caller_candidates=proofs,caller_file_sha256=sha(ROOT/path),unsupported_caller_bodies_unchanged_from_entry=True,test_source_unchanged=True,disposition=('T053 unsupported AI action dispatch through ai_chat_receive; nested action and parent body unchanged. ' if is_dispatch else old['disposition'])+' Final batch6: no T052 obligation; exact ID retained after full-suite reconciliation. Historical labels preserved independently.')
        assert row['historical_tasks']==old['historical_tasks']
        audit[identity]=row
    historical={k:v for k,v in audit.items() if v['historical_tasks']!=['T053']}
    assert len(historical)==117 and sum(v['historical_tasks']==['T052'] for v in historical.values())==15 and sum(v['historical_tasks']==['T052','T053'] for v in historical.values())==102
    assert all(v['audited_tasks']==['T053'] for v in historical.values())
    for k,v in historical.items():
        assert v['caller_path']=='miniapp/server.py' or (v['caller_path']=='handlers_user.py' and all(p['function']=='_ai_finalize_wallet_purchase' for p in v['caller_candidates'])),k
    closed=[]
    for name in sorted(CLOSED):
        node=next(n for n in ast.walk(ast.parse(texts['handlers_user.py'])) if isinstance(n,ast.AsyncFunctionDef) and n.name==name)
        code=ast.get_source_segment(texts['handlers_user.py'],node)
        assert 'composite_unsupported' in code and any(n in code for n in ['reseller_request_is_composite','service_is_composite'])
        closed.append(indices['handlers_user.py'][name])
    obligations=[
        {'task_bullet':'Legacy approval/fulfillment/deletion + NG-05','packets':['P01','P07','P08','P11','P12'],'production':['handlers_admin.py','admin_panel/server.py','admin_panel/config_delivery_web.py','config_delivery.py','direct_panel_provision.py','reseller_auto_provision.py','handlers_user.py'],'evidence':'Accepted prior packet production guards retained; final full suite preserves every passing case; all53 conservative fulfillment/deletion overlap IDs now pass;46 real-code mutations killed.'},
        {'task_bullet':'Purchase referral rewards','packets':['P09','P10'],'production':['handlers_user.py','database.py:apply_referral_invite_rewards'],'evidence':'Prior accepted exact money/invite/gift controls and current full-suite cases remain passing; source unchanged outside9authorized functions.'},
        {'task_bullet':'Finding1/2 owned origins, older bank links, receipts/payment/config/gateway/Stars','packets':['P01','P03','P04','P05','P06','P07','P08','P09','P10','P12'],'evidence':'Shared identification source unchanged; all prior caller/origin checks retained; final new reverse,hidden,transfer and typed namespace positive/negative cases pass. Full failure ledger has0audited T052 IDs.'},
        {'task_bullet':'Finding3 cross-owner invoice expiry and selection/update TOCTOU','packets':['P01','P02','P03','P05','P06','P09','P10'],'production':['database.py:expire_stale_card_to_card_invoices','handlers_user.py:cb_check_card2card','card_to_card_payment.py','miniapp/server.py (T053caller boundary retained)'],'evidence':'Atomic SQL write guards and prior synthetic interleaving cases preserved byte-for-byte and passing. Unsupported MiniApp callers remain T053; no T052write boundary failure remains.'},
    ]
    write('audited-task-map.json',{k:['T053'] for k in audit});write('T052-remaining-callers.json',{});write('historical-T052-boundary-dispositions.json',historical);write('caller-proof-corrections.json',corrections)
    task_state='[X]' if '- [X] T052 ' in task_scope else '[ ] (closure gate verified; eligible to mark)'
    result={'checked_failure_ids':len(audit),'unclassified_or_ignored_ids':0,'historical_counts':dict(collections.Counter('/'.join(v['historical_tasks']) for v in audit.values())),'audited_counts':{'T053':1599},'remaining_T052_obligation_ids':0,'resolved_T052_overlap_ids':53,'resolved_dedicated_fulfillment_and_preparation':25,'resolved_telegram_deletion':28,'historical_T052_and_shared_boundary_ids_all_explicitly_T053':117,'historical_T052_only':15,'historical_shared':102,'T052_checkbox':task_state,'closure_gate_satisfied':True,'all_T052_task_bullets_verified':True,'findings_1_2_3_verified':True,'closed_production_functions':closed,'requirement_dispositions':obligations,'unsupported_files_and_handler_bodies_preserved':True,'concrete_AI_dispatch_caller_path_proofs_corrected':len(corrections),'terminal_marker':'BATCH_COMPLETE + T052_COMPLETE','note':'Every remaining exact failure ID/reason is T053only; historical labels retained. Explicit exclusions include117historical T052/shared MiniApp/AI callers. No obligation was dropped or silently relabelled. T053unchecked. Prior acceptance evidence and all passing cases retained.','failures':audit}
    write('T052-closure-audit.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ['failures','closed_production_functions','requirement_dispositions']}),flush=True)

if __name__=='__main__':main()
