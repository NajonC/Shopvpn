"""Final finite B23 metadata settlement, no behavioral checks or later work."""
from pathlib import Path
import hashlib,importlib.util,json,subprocess
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(__file__).resolve().parent;REV=HERE.parent;BASE=Path('/home/nojan/.local/state/shopvpn-batch98-20261204')
read=lambda p:json.loads(p.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();write=lambda n,d:(HERE/n).write_text(json.dumps(d,indent=2)+'\n')
def main():
 a=read(HERE/'B23-accounting.json');preserve=read(HERE/'B23-preservation.json');entry=read(BASE/'entry.json');own=read(HERE/'B23-thread-final.json');thread=own['own_thread_read']['thread'];assert thread['pendingRequestCount']==0 and not thread['pendingBackgroundTasks'];assert own['settle_tool_result']['settlesWhenTurnEnds'];assert thread['threadId']==a['runtime_settings']['thread']
 s=importlib.util.spec_from_file_location('runtime',REV/'T050-R-P32/runtime-current/runtime_identity.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);rt=m.observe();assert rt['identity']==read(BASE/'runtime-baseline.json')['identity'];write('B23-runtime-settlement.json',rt)
 assert len(entry['exclusions'])==17 and all(sha(ROOT/p)==v for p,v in entry['exclusions'].items());changed=[p for p,h in entry['tracked_hashes'].items() if sha(ROOT/p)!=h];assert changed==['specs/001-composite-subscriptions/tasks.md'];old=subprocess.check_output(['git','show',entry['head']+':specs/001-composite-subscriptions/tasks.md'],cwd=ROOT,text=True);assert (ROOT/'specs/001-composite-subscriptions/tasks.md').read_text().startswith(old)
 for task in ('T050','T051','T052','T053'):assert '- [ ] '+task+' ' in (ROOT/'specs/001-composite-subscriptions/tasks.md').read_text()
 runs=[];services={};by_path={};scratches=[]
 for packet in ('P45','P46'):
  h=REV/('T050-R-'+packet);settle=read(h/(packet+'-settlement.json'));runs+=settle['runs'];services.update(settle['owned_services'])
  for row in read(h/(packet+'-external-evidence-index.json'))['files']:
   if row['path'] in by_path:assert by_path[row['path']]==row
   by_path[row['path']]=row
  for ev in [h/'evidence.json',*h.glob('excluded-campaign-*/evidence.json'),h/'full-inputs.json']:
   scratch=Path(read(ev)['scratch']);assert not scratch.exists();scratches.append(str(scratch))
 for unit in services:
  state=subprocess.check_output(['systemctl','--user','show',unit,'-p','MainPID','-p','ActiveState','-p','SubState'],text=True);assert 'MainPID=0' in state and 'ActiveState=inactive' in state;services[unit]=state
 assert not subprocess.check_output(['systemctl','--user','list-units','--all','shopvpn-batch98*','--no-legend'],text=True).strip()
 assert len(runs)==4 and len({r['run_id'] for r in runs})==4
 for r in runs:
  run=Path('/home/nojan/.local/state/shopvpn-verification')/r['run_id']
  for n in ('manifest','result','reviewed','notification'):assert read(run/(n+'.json'))==r[n]
  assert r['notification']['status']=='delivered' and r['manifest']['thread_id']==thread['threadId'] and r['result']['source_changed'] is False
 # Exact tested code/tests/tools remain stable through settlement.
 for packet in ('P45','P46'):
  h=REV/('T050-R-'+packet)
  for name,key in [('evidence.json','inputs'),('full-inputs.json','inputs')]:
   for path,value in read(h/name)[key].items():assert sha(ROOT/path)==value,(packet,path)
 for path,value in entry['plans_byte_equal'].items():assert sha(ROOT/path)==value,path
 # Immutable prior/current raw evidence remains exactly pinned. No historical runs acknowledged.
 for label,idx in preserve['prior_external_indexes'].items():
  f=ROOT/idx['index'];assert sha(f)==idx['index_sha256']
  for row in read(f)['files']:
   f=Path(row['path']);assert f.stat().st_size==row['bytes'] and sha(f)==row['sha256'],(label,str(f))
 assert not (ROOT/'.specify/extensions.yml').exists()
 assert not subprocess.check_output(['git','diff','HEAD','--name-only'],cwd=ROOT,text=True).strip()
 head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip();branch=subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip();counts=list(map(int,subprocess.check_output(['git','rev-list','--left-right','--count','@{u}...HEAD'],cwd=ROOT,text=True).split()));assert branch=='001-composite-subscriptions-impl' and counts==[0,115]
 git={'branch':branch,'entry_head':entry['head'],'head_before_final_metadata_commit':head,'accepted_accounting_commit':head,'upstream_behind_ahead_before_final_metadata':counts,'packet_commits':a['packet_commits'],'final_metadata_commit':'actual hash reported by source final, no self-referential hash invented','expected_final_ahead_behind':[116,0],'tracked_index_before_final_metadata':'clean; only explicitly named finalmetadata and additive tasks pointer follow','all17exclusions':entry['exclusions'],'all17exclusions_match_entry_returnmanifest':True,'all_preexisting_tracked_bytes_except_additive_tasks_unchanged':True,'production_source_changes':False,'no_push_reset_worktree':True,'task_checkboxes':'T050/T051/T052/T053 unchecked'};write('B23-git-review.json',git)
 pending={k:0 for k in ('checks','notifications','questions','requests','delegations','background_work','assigned_responsibilities')}
 record={'status':'all_assigned_batch98_checks_notifications_questions_requests_delegations_backgroundwork_and_responsibilities_settled','accounting':'B23-accounting.json','accepted_accounting_commit':head,'runtime_settings':a['runtime_settings'],'runtime_identity':rt['identity_sha256'],'runs':runs,'owned_services':services,'all_transient_batch98_services_collected':True,'owned_scratches_confirmed_absent':scratches,'pending':pending,'own_thread_pending_requests':0,'own_thread_pending_background_tasks':[],'settle_tool_result':own['settle_tool_result'],'source_thread_settlement':'tool confirmed settlesWhenTurnEnds; finalsource follows finalcommit and one queuedreport','supervisor_notification':'one complete settled report queued after finalmetadata commit to literal environment6702b80d-8413-4716-8002-71572e618486/thread6b30a9cf-ca29-410f-981f-dbd7f3c507cb modequeue; matching sourcefinal immediately follows','git':git,'preservation':{'path':'B23-preservation.json','restored_files':preserve['restored_files'],'restored_bytes':preserve['restored_bytes'],'prior_external_indexes':preserve['prior_external_indexes']},'hooks':'FreshBashprerequisites atentry;26/26requirementsread-onlyPASS;noextensions.yml/nohooks atentry andsettlement','unwaived_concerns':preserve['historical_dispositions'],'splits':[],'unfinished_assigned_families':[],'new_blockers':[],'scope_stop':'STOP98,no99worker/laterbatch/correctivebatch/finalclosureaudit/T050completion/T051–T053productionimplementation'};write('B23-final-settlement.json',record)
 for p in BASE.rglob('*'):
  if p.is_file():by_path[str(p)]={'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)}
 for row in by_path.values():
  p=Path(row['path']);assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256']
 write('B23-current-external-evidence-index.json',{'files':sorted(by_path.values(),key=lambda r:r['path']),'files_count':len(by_path),'bytes':sum(r['bytes'] for r in by_path.values()),'mismatches':[],'prior_indexes_preserved_separately':preserve['prior_external_indexes']})
 print(json.dumps({'settled_runs':4,'services_collected':True,'scratches_absent':len(scratches),'pending':pending,'external_files':len(by_path),'runtime':rt['identity_sha256'],'remaining':[a['remaining_family_count'],a['remaining_association_count'],a['remaining_packet_count'],a['remaining_planned_batch_count']]}))
if __name__=='__main__':main()
