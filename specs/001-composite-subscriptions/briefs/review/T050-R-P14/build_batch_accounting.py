"""B07 finite-ledger, settlement, preservation and failure reconciliation audit.

Read-only over tested and historic inputs; writes only batch acceptance artifacts.
"""
import hashlib,json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[5];HERE=Path(__file__).resolve().parent
STATE=Path('/home/nojan/.local/state/shopvpn-batch82')
THREAD='mcp:launch:c261a472e25bbc290205c9b848d87fddce8b8cbbc0d09b52054278769de5bd9e'
START='84c86799bf3fae920e5d172d850cfb8a8f157e8d'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n')

def main():
 base=HERE.parent;priorpath=base/'T050-R-P12/B06-accounting.json';prior=read(priorpath);plan=read(base/'T050-closure/post-B06-corrective-plan.json')
 assert prior['remaining_finite_ledger']==[f for f in plan['families'] if f['id'] not in prior['completed_families']]
 assigned=['R20','R21','R22'];done=prior['completed_families']+assigned
 remaining=[f for f in prior['remaining_finite_ledger'] if f['id'] not in assigned]
 packets={p:fs for p,fs in plan['packets'].items() if any(f not in done for f in fs)}
 batches={b:ps for b,ps in plan['batches'].items() if any(p in packets for p in ps)}
 callers={(c['path'],c['caller']) for f in remaining for c in f['callers']}
 associations={(c['path'],c['caller'],finding) for f in remaining for c in f['callers'] for finding in c['findings']}
 memberships={(f['id'],c['path'],c['caller']) for f in remaining for c in f['callers']}
 counts={'families':len(remaining),'packets':len(packets),'planned_batches':len(batches),'distinct_primary_callers':len(callers),'finding_caller_associations':len(associations),'family_caller_memberships':len(memberships)}
 assert counts=={'families':48,'packets':33,'planned_batches':17,'distinct_primary_callers':102,'finding_caller_associations':102,'family_caller_memberships':102},counts
 manifest=read(Path('/home/nojan/shopvpn-transfer/handoff-manifest.json'))
 for p,value in manifest['preserved_untracked_sha256'].items():assert sha(ROOT/p)==value,p
 assert not subprocess.check_output(['git','diff','--binary'],cwd=ROOT)
 assert not subprocess.check_output(['git','diff','--cached','--binary'],cwd=ROOT)
 flags=subprocess.check_output(['git','ls-files','-v'],cwd=ROOT,text=True).splitlines();assert not [s for s in flags if s[0].islower() or s[0]=='S']
 for head in [manifest['baseline_head'],START]:subprocess.run(['git','merge-base','--is-ancestor',head,'HEAD'],cwd=ROOT,check=True)
 # No preexisting tracked path changed; only the two new packet directories/briefs/tests.
 changed=subprocess.check_output(['git','diff','--name-status',START,'HEAD'],cwd=ROOT,text=True).splitlines()
 assert all(s.startswith('A\t') for s in changed)
 assert all(any(s.split('\t',1)[1].startswith(p) for p in ['specs/001-composite-subscriptions/briefs/review/T050-R-P13/','specs/001-composite-subscriptions/briefs/review/T050-R-P14/','specs/001-composite-subscriptions/briefs/T050-R-P13.md','specs/001-composite-subscriptions/briefs/T050-R-P14.md','tests/integration/test_composite_stored_termination.py','tests/integration/test_composite_open_request_selectors.py']) for s in changed)
 historical=[]
 for index,transferred in [(Path('/home/nojan/shopvpn-transfer/evidence-index.json'),True),(base/'T050-R-P12/B06-external-evidence-index.json',False)]:
  data=read(index)
  for row in data['files']:
   p=Path('/home/nojan/shopvpn-handoff-evidence')/row['archive_path'] if transferred else Path(row['path'])
   assert p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],p
  historical.append({'index':str(index),'sha256':sha(index),'verified_files':len(data['files']),'mapping':'original /home/nojan/.local/state/<path> => /home/nojan/shopvpn-handoff-evidence/state/<path>' if transferred else 'actual local batch81 paths'})
 tasks=(ROOT/'specs/001-composite-subscriptions/tasks.md').read_text()
 assert all(re.search(r'^- \[ \] '+t+r'\b',tasks,re.M) for t in ['T050','T051','T052','T053'])
 actual_runs=[];roots={STATE}
 expected={
 'ebdde6a07a214efc81ab4d8119ad3107':'excluded whole campaign zero counts: fixture project signature TypeError',
 '2f3ede80d2ad4e10a3b5abefad594748':'excluded whole campaign zero counts: fixture nested nonreentrant lock timeout',
 '5a5240e768ec43ff8b92f83a9e9e1ddf':'excluded whole campaign zero counts: intended reason-assertion mapping error',
 'c841acddc709413f95f127b791122502':'accepted P13 campaign',
 'a996ca121e594b9bbdce29125c4e4ce7':'accepted P13 complete offline',
 'e639f9d751a045248a1bc2f53cec9e99':'excluded whole campaign zero counts: preexecution no-op comparator error',
 '0d7a2fd8f13549c9b382b5a240b6b646':'accepted P14 campaign',
 'afc6ea16daeb42a1a7fcb41f29b4067c':'accepted P14 complete offline'}
 actual={}
 for d in (Path.home()/'.local/state/shopvpn-verification').iterdir():
  if not (d/'manifest.json').exists():continue
  m=read(d/'manifest.json')
  if m['thread_id']==THREAD:actual[d.name]=(d,m)
 assert actual.keys()==expected.keys()
 for run,disposition in expected.items():
  d,m=actual[run];r=read(d/'result.json');review=read(d/'reviewed.json');n=read(d/'notification.json')
  assert r['source_after']==m['source'] and not r['source_changed'];assert n['status']=='delivered'
  assert m['timeout_seconds']==1800 and m['kill_grace_seconds']==15 and m['t3_base_dir']=='/home/nojan/.t3'
  assert m['t3']=='/home/nojan/.t3/wsl-runtime/sha256-a6795b4f70039126dd75f331d257cab061dee9a8097623b18a309d1d3257ff27/t3'
  versions=[]
  for original,value in m['source']['files_sha256'].items():
   p=Path(original);rel=p.relative_to(ROOT) if p.is_relative_to(ROOT) else Path('external')/p.name
   saved=STATE/'input-versions'/run/rel
   assert sha(saved)==value,(run,p,saved)
   versions.append({'original_path':original,'sha256':value,'preserved_version':str(saved)})
  actual_runs.append({'run_id':run,'run_dir':str(d),'disposition':disposition,'manifest':m,'result':r,'reviewed':review,'notification':n,'logpath':str(d/'check.log'),'log_sha256':sha(d/'check.log'),'preserved_input_versions':versions})
  roots.add(d)
 for packet in ['P13','P14']:
  h=base/f'T050-R-{packet}'
  for p in [h/'evidence.json',*h.glob('excluded-campaign-*/evidence.json')]:
   e=read(p);roots.add(Path(e['logs']));assert not Path(e['scratch']).exists()
  f=read(h/'full-inputs.json');roots.add(Path(f['diagnostics']));assert f['scratch_cleaned'] and not Path(f['scratch']).exists()
 old=read(base/'T050-R-P12/offline-failures.json');final=read(HERE/'offline-failures.json')
 new={**read(base/'T050-R-P13/expected_failures.json'),**read(HERE/'expected_failures.json')}
 assert not old.keys()&new.keys() and final.keys()==old.keys()|new.keys()
 def stable(s):
  s=re.sub(r'0x[0-9a-fA-F]+','<address>',s.splitlines()[0]);return re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}','<datetime>',s)
 assert all(stable(final[k])==stable(v) for k,v in {**old,**new}.items())
 write(HERE/'B07-failure-reconciliation.json',{'baseline':str(base/'T050-R-P12/offline-failures.json'),'baseline_sha256':sha(base/'T050-R-P12/offline-failures.json'),'inherited_count':len(old),'inherited_ids':sorted(old),'new':new,'implementing_tasks':{'T053':sorted(new)},'changed':{},'canonical_reason_changes':{},'unexpected':[],'lost':[],'full_reason_source':str(HERE/'offline-failures.json')})
 settlement={'status':'all8actual runner records terminal/reviewed/acknowledged; only final reporting turn active until end','runs':actual_runs,'runner_source_sha256':sha(ROOT/'.agents/skills/speckit-delegate/scripts/verification_runner.py'),'callback_smoke':'already accepted batch81 proof documentary only; no duplicate smoke or counts','pending_checks':[],'pending_requests':[],'pending_delegations':[]}
 write(HERE/'B07-settlement.json',settlement)
 preservation={'entry_head':START,'packet_head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'original17_untracked_sha256':manifest['preserved_untracked_sha256'],'tracked_index_clean_before_accounting':True,'no_masking_flags':True,'all_imported_history_ancestral':True,'all_preexisting_tracked_paths_unchanged':True,'historical_evidence_verified':historical,'tasks_unchecked':['T050','T051','T052','T053'],'source_only_synthetic_scratch_cleaned':True,'no_hook_file':not (ROOT/'.specify/extensions.yml').exists()}
 write(HERE/'preservation-review.json',preservation)
 write(HERE/'runtime-review.json',read(STATE/'runtime-review.json'))
 for n in ['entry.json','dependencies.json','pip-freeze-all.txt','launch.py']:(HERE/n).write_bytes((STATE/n).read_bytes())
 p13=read(base/'T050-R-P13/offline-review.json');p14=read(HERE/'offline-review.json')
 metrics={k:v for k,v in p13.items() if k not in ['commands','cwd','diagnostic_hashes','exit_codes']};metrics14={k:v for k,v in p14.items() if k not in ['commands','cwd','diagnostic_hashes','exit_codes']}
 accounting={'status':'B07 accepted unsplit; final accounting bound to containing commit and settled source report','overall_batch':82,'baseline_head':START,'baseline_accounting':prior['baseline_accounting'],'prior_accounting_path':str(priorpath.relative_to(ROOT)),'prior_accounting_sha256':sha(priorpath),'completed_families':done,'assigned_completed_families':assigned,'assigned_membership':{'P13':['R20','R21'],'P14':['R22']},'completed_packets':prior['completed_packets']+['P13','P14'],'completed_batches':prior['completed_batches']+['B07'],'remaining':counts,'remaining_finite_ledger':remaining,'remaining_packets':packets,'remaining_batches':batches,'remaining_callers':[{'path':p,'caller':c} for p,c in sorted(callers)],'counts_derivation':'Filter only R20/R21/R22 from immediately accepted B06 exact structured ledger; assert every prior family equals full committed plan; independently derive path/caller, path/caller/finding, family/path/caller sets and exact packet/batch membership. No blind subtraction.','packet_order':['P13','P14'],'packet_commits':{'P13':'145a61ec9bd009d563d5783eefd09a73ebcc3415','P14':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()},'test_accounting':{'assigned_families':3,'distinct_named_callers':5,'new_primary_selector_effect_cases':10,'new_test_cases':25,'new_negative_cases':10,'new_positive_controls':15,'changed_historical_cases':0,'P13_reference_executions':45,'P13_new_cases':20,'P13_reused_dependency_executions':25,'P13_behavioral_kills':65,'P14_reference_executions':25,'P14_new_cases':5,'P14_reused_dependency_executions':20,'P14_behavioral_kills':15,'batch_reference_executions':70,'batch_reused_dependency_executions':45,'batch_behavioral_kills':80,'P13_expanded_LM_admission_mutations':36,'P13_reexecuted_positive_order_mutations':29,'P14_menu_admission_and_identity_mutations':15,'historical_mutation_execution_results_reused':0,'excluded_whole_campaigns':4,'excluded_whole_offlines':0,'excluded_acceptance_counts':0,'smoke_runs':0,'accepted_complete_offlines':2,'P13_offline':metrics,'P14_offline':metrics14,'relative_B06_unchanged_failures':4818,'relative_B06_changed_reasons':0,'relative_B06_new_failures':10},'forecast':{'total_lower_likely_upper_batches':[24,24,25],'remaining_lower_likely_upper_batches':[17,17,18],'likely_total_packets':47,'upper_total_packets':50,'likely_remaining_packets':33,'upper_remaining_packets':36,'conditional_split_reasons':plan['estimate']['conditional_splits'],'separate_final_closure_review':1,'separate_final_verification_allowance_suites':1,'reason':'B07unsplit;exactly2acceptedcompleteofflines. Four incomplete campaigns add attempts only. Conditional P15/P33/P35 split reasons retained. Closure/final verification separate and unauthorized; estimates authorize nothing.'},'preservation_review':'preservation-review.json','runs':[{'run_id':r['run_id'],'disposition':r['disposition']} for r in actual_runs],'splits':[],'unfinished_assigned':[],'pending_checks':[],'pending_requests':[],'pending_delegations':[],'pending_responsibilities':[],'bounds':'Test-only corrective coverage. Original36/GAP01/C01-C21/R01-R19 preserved within exact bounds; R20-R22 added only assigned LM caller/effect scopes. Both WEB/DEDICATED primary-only allocation/log/completion-notification concerns stand. Composite refusal in any list position required; no production safeguard/parser/decoder repair or implementation. T014/T016 race concerns unfixed/unwaived. Approved ordinary manual-payment/full-renewal, unrelated topups, invite-only relationships/rewards, nonfixed/freeform preserved. T192/T211-T214/broaderweb/payment/G-P/authority/durability/live/release remain separate. T050/T051-T053 unchecked. No push/reset/worktree/PR/closure/returnbundle/laterworker. Only final report turn active, executedModel unknown until terminal.','stop_after_assigned_batch':True}
 write(HERE/'B07-accounting.json',accounting)
 files={}
 for folder in sorted(roots):
  for p in folder.rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts:files[str(p)]={'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)}
 write(HERE/'B07-external-evidence-index.json',{'note':'All newly required external batch82 runner records/results/reviews/logs/input versions and campaign/offline XML/collection/diagnostics preserved for eventual authorized transfer. No bundle prepared/transmitted. Final source report will also be retained separately in shopvpn-batch82 after final commit; no self-referential hash.','roots':sorted(map(str,roots)),'files':[files[p] for p in sorted(files)]})
 print(json.dumps({'remaining':counts,'runs':len(actual_runs),'external_files':len(files),'new_failure_ids':list(new),'packet_commits':accounting['packet_commits']},ensure_ascii=False))
if __name__=='__main__':main()
