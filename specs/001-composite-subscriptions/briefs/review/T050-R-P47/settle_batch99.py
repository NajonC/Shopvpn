"""Batch99 bookkeeping settlement only; no closure audit or behavior execution."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(__file__).resolve().parent;BASE=Path('/home/nojan/.local/state/shopvpn-batch99-20261204')
read=lambda p:json.loads(p.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();write=lambda n,d:(HERE/n).write_text(json.dumps(d,indent=2)+'\n')
def main():
 a=read(HERE/'B24-accounting.json');entry=read(BASE/'entry.json');own=read(HERE/'B24-thread-final.json');t=own['own_thread_read']['thread'];assert not t['pendingRequestCount'] and not t['pendingBackgroundTasks'] and own['settle_tool_result']['settlesWhenTurnEnds']
 preserve=read(BASE/'exit-preservation/B24-preservation.json');assert preserve['changed_entry_paths']==['specs/001-composite-subscriptions/tasks.md'];write('B24-exit-preservation.json',preserve)
 for p,h in entry['tracked_hashes'].items():
  if p!='specs/001-composite-subscriptions/tasks.md':assert sha(ROOT/p)==h,p
 assert all(sha(ROOT/p)==h for p,h in entry['exclusions'].items()) and len(entry['exclusions'])==17
 old=subprocess.check_output(['git','show',entry['head']+':specs/001-composite-subscriptions/tasks.md'],text=True);tasks=(ROOT/'specs/001-composite-subscriptions/tasks.md').read_text();assert tasks.startswith(old)
 for n in ('T050','T051','T052','T053'):assert '- [ ] '+n+' ' in tasks
 for p,h in entry['plans_byte_equal'].items():assert sha(ROOT/p)==h
 for name in ('evidence.json','full-inputs.json'):
  data=read(HERE/name);assert not Path(data['scratch']).exists()
  for p,h in data['inputs'].items():assert sha(ROOT/p)==h,p
 settlement=read(HERE/'P47-settlement.json');services={}
 for unit in settlement['owned_services']:
  state=subprocess.check_output(['systemctl','--user','show',unit,'-p','MainPID','-p','ActiveState','-p','SubState'],text=True);assert 'MainPID=0' in state and 'ActiveState=inactive' in state;services[unit]=state
 assert not subprocess.check_output(['systemctl','--user','list-units','--all','shopvpn-batch99*','--no-legend'],text=True).strip()
 for r in settlement['runs']:
  run=Path('/home/nojan/.local/state/shopvpn-verification')/r['run_id']
  for n in ('manifest','result','reviewed','notification'):assert read(run/(n+'.json'))==r[n]
  assert r['manifest']['thread_id']==t['threadId'] and r['notification']['status']=='delivered' and not r['result']['source_changed']
 s=importlib.util.spec_from_file_location('runtime',HERE.parent/'T050-R-P32/runtime-current/runtime_identity.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);rt=m.observe();assert rt['identity']==read(BASE/'runtime-baseline.json')['identity'];write('B24-runtime-settlement.json',rt)
 head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip();counts=list(map(int,subprocess.check_output(['git','rev-list','--left-right','--count','@{u}...HEAD'],text=True).split()));assert counts==[0,118]
 assert not subprocess.check_output(['git','diff','HEAD','--name-only'],text=True).strip()
 git={'branch':'001-composite-subscriptions-impl','entry_head':entry['head'],'packet_commits':a['packet_commits'],'accepted_accounting_commit':head,'head_before_final_metadata_commit':head,'upstream_behind_ahead_before_final_metadata':counts,'expected_final_ahead_behind':[119,0],'final_metadata_commit':'actual SHA reported by source final; no self-referential SHA invented','tracked_index_before_metadata':'clean','all17exclusions':entry['exclusions'],'all17match_entry_returnmanifest':True,'only_preexisting_changed_path':'additive tasks pointer','task_checkboxes':'T050/T051/T052/T053 unchecked','no_production_acceptedtest_spec_contract_skill_sharedconfig_runtime_package_decoder_concurrencyhelper_change':True,'no_push_reset_worktree':True};write('B24-git-review.json',git)
 pending={k:0 for k in ('checks','notifications','questions','requests','delegations','background_work','assigned_responsibilities')}
 record={'status':'all_assigned_batch99_acceptance_accounting_checks_notifications_questions_requests_delegations_backgroundwork_and_responsibilities_settled','accounting':'B24-accounting.json','accepted_accounting_commit':head,'runs':settlement['runs'],'owned_services':services,'all_batch99_services_collected':True,'owned_scratches_confirmed_absent':[read(HERE/n)['scratch'] for n in ('evidence.json','full-inputs.json')],'pending':pending,'own_thread_pending_requests':0,'own_thread_pending_background_tasks':[],'settle_tool_result':own['settle_tool_result'],'source_thread_settlement':'supported settle applies at final turn end; complete source final immediately follows ONE queued matching report','supervisor_notification':'after final commit ONE modequeue complete matching report to literal environment6702b80d-8413-4716-8002-71572e618486/thread6b30a9cf-ca29-410f-981f-dbd7f3c507cb','runtime_identity':rt['identity_sha256'],'runtime_settings':a['runtime_settings'],'git':git,'preservation':preserve,'splits':[],'unfinished_assigned_families':[],'new_blockers':[],'Rplan_remaining':[0,0,0,0],'separate_closure_final_verification':'unperformed/outsideauthorization; zero remainder does not completeT050','T050_complete':False,'T051_T053_implemented':False,'STOP':'STOP99,no100/laterworker/extra correctivebatch/finalclosureaudit/finalverification/T050completion/T051–T053productionimplementation'};write('B24-final-settlement.json',record)
 paths={row['path']:row for row in read(HERE/'P47-external-evidence-index.json')['files']}
 for p in BASE.rglob('*'):
  if p.is_file():paths[str(p)]={'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)}
 for row in paths.values():
  p=Path(row['path']);assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],str(p)
 write('B24-current-external-evidence-index.json',{'files':sorted(paths.values(),key=lambda r:r['path']),'files_count':len(paths),'bytes':sum(r['bytes'] for r in paths.values()),'mismatches':[],'prior_indexes_preserved_separately':preserve['prior_external_indexes']})
 print({'settled_runs':2,'services_collected':True,'scratches_absent':2,'pending':pending,'external_files':len(paths),'runtime':rt['identity_sha256']})
if __name__=='__main__':main()
