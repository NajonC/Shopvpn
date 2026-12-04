"""Final finite metadata settlement. No behavioral execution or later work."""
from pathlib import Path
import hashlib,json,subprocess,importlib.util
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(__file__).resolve().parent;BASE=Path('/home/nojan/.local/state/shopvpn-batch94-20261203');REV=HERE.parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();read=lambda p:json.loads(p.read_text());write=lambda n,d:(HERE/n).write_text(json.dumps(d,indent=2)+'\n')
def main():
 a=read(HERE/'B19-accounting.json');aggregate=read(HERE/'B19-finite-92-94-aggregate.json');preserve=read(HERE/'B19-preservation.json');entry=read(BASE/'entry.json');own=read(HERE/'B19-thread-final.json');assert own['own_thread_read']['thread']['pendingRequestCount']==0 and not own['own_thread_read']['thread']['pendingBackgroundTasks'];assert own['settle_tool_result']['settlesWhenTurnEnds']
 spec=importlib.util.spec_from_file_location('runtime',REV/'T050-R-P32/runtime-current/runtime_identity.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);runtime=m.observe();assert runtime['identity']==read(BASE/'runtime-baseline.json')['identity'];write('B19-runtime-settlement.json',runtime)
 assert len(entry['exclusions'])==17 and all(sha(ROOT/p)==v for p,v in entry['exclusions'].items());changed=[p for p,v in entry['tracked_hashes'].items() if sha(ROOT/p)!=v];assert changed==['specs/001-composite-subscriptions/tasks.md'];original=subprocess.check_output(['git','show',entry['head']+':specs/001-composite-subscriptions/tasks.md'],cwd=ROOT,text=True);assert (ROOT/'specs/001-composite-subscriptions/tasks.md').read_text().startswith(original)
 runs=[];units={};by_path={}
 for packet in ('P37','P38'):
  h=REV/('T050-R-'+packet);s=read(h/(packet+'-settlement.json'));runs+=s['runs'];units.update(s['owned_services'])
  for row in read(h/(packet+'-external-evidence-index.json'))['files']:
   if row['path'] in by_path:assert by_path[row['path']]==row
   by_path[row['path']]=row
  for scratch in s['scratches_cleaned']:assert not Path(scratch).exists()
 for unit in units:
  state=subprocess.check_output(['systemctl','--user','show',unit,'-p','MainPID','-p','ActiveState','-p','SubState'],text=True);assert 'MainPID=0' in state and 'ActiveState=active' not in state;units[unit]=state
 assert not subprocess.check_output(['systemctl','--user','list-units','--all','shopvpn-batch94*','--no-legend'],text=True).strip()
 assert len(runs)==8 and len({r['run_id'] for r in runs})==8 and all(r['reviewed'] and r['notification']['status'] in ('delivered','suppressed') for r in runs)
 for r in runs:
  run=Path('/home/nojan/.local/state/shopvpn-verification')/r['run_id'];assert read(run/'result.json')==r['result'];assert read(run/'notification.json')==r['notification'];assert read(run/'reviewed.json')==r['reviewed']
 git={'branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip(),'entry_head':entry['head'],'head_before_final_metadata_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'upstream_behind_ahead_before_final_metadata':list(map(int,subprocess.check_output(['git','rev-list','--left-right','--count','@{u}...HEAD'],cwd=ROOT,text=True).split())),'packet_commits':a['packet_commits'],'accepted_accounting_commit':'a87379e69ed4adad2559d2208a775b3a4c074033','final_metadata_commit':'actual hash reported by source final, no self-referential hash fabricated','expected_final_ahead_behind':[100,0],'tracked_index_diff_before_final_metadata':'clean; only named new final metadata and additive task pointer will be committed','all17exclusions':entry['exclusions'],'all17exclusions_match_entry_returnmanifest':True,'production_source_changes':False,'no_push_reset_worktree':True,'task_checkboxes':'T050/T051/T052/T053 remainunchecked'};assert git['branch']=='001-composite-subscriptions-impl' and git['upstream_behind_ahead_before_final_metadata']==[0,99]
 write('B19-git-review.json',git)
 pending={k:0 for k in ('checks','notifications','questions','requests','delegations','background_work','assigned_responsibilities')}
 record={'status':'all_assigned_batch94_checks_notifications_questions_requests_delegations_backgroundwork_and_responsibilities_settled','runtime_settings':a['runtime_settings'],'runtime_identity':runtime['identity_sha256'],'runs':runs,'owned_services':units,'all_transient_batch94_services_collected':True,'all_owned_scratch_cleaned':True,'pending':pending,'own_thread_pending_requests':0,'own_thread_pending_background_tasks':[],'settle_tool_result':{'settlesWhenTurnEnds':True},'supervisor_notification':'one COMPLETESETTLED94 report queued after final metadata commit; matching actualsourcefinal immediately follows','git':git,'preservation':{'path':'B19-preservation.json','restored_files':preserve['restored_files'],'restored_bytes':preserve['restored_bytes'],'prior_external_indexes':preserve['prior_external_indexes']},'hooks':'No.specify/extensions.yml;none registered;requirementschecklist26/26read-onlyPASS;prerequisiteBashrunfresh','unwaived_concerns':preserve['historical_dispositions'],'unfinished_assigned_families':[],'splits':[],'new_blockers':[],'accounting':'B19-accounting.json committed before finiteaggregate','aggregate_source':'B19-finite-92-94-aggregate.json onlycommittedB17/B18/B19','scope_stop':'HARDSTOP94. No95/laterpacket/worker/extra correctivebatch/finalclosureaudit/T050completion.'};write('B19-final-settlement.json',record)
 for p in BASE.rglob('*'):
  if p.is_file():by_path[str(p)]={'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)}
 for row in by_path.values():
  p=Path(row['path']);assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256']
 write('B19-current-external-evidence-index.json',{'files':sorted(by_path.values(),key=lambda r:r['path']),'files_count':len(by_path),'bytes':sum(r['bytes'] for r in by_path.values()),'mismatches':[],'prior_indexes_preserved_separately':preserve['prior_external_indexes']})
 print(json.dumps({'settled_runs':8,'all_services_collected':True,'pending':pending,'external_files':len(by_path),'runtime':runtime['identity_sha256'],'remaining':[a['remaining_family_count'],a['remaining_association_count'],a['remaining_packet_count'],a['remaining_planned_batch_count']],'finite_aggregate':[aggregate['unique_new_case_count'],aggregate['new_pass_count'],aggregate['missing_count'],aggregate['accepted_reference_executions'],aggregate['valid_mutation_kills'],aggregate['accepted_complete_offline_suites']]}))
if __name__=='__main__':main()
