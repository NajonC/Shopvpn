"""B06 finite accounting from immediately accepted B05 ledger and actual local evidence."""
from pathlib import Path
import hashlib,json,shutil,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4];STATE=Path('/home/nojan/.local/state/shopvpn-batch81')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text())
def write(p,x):p.write_text(json.dumps(x,indent=2)+'\n')
RUNS=[('e9a5abc587c74617954c3dc1d4212548','smoke only zero acceptance counts'),('721e643388834a2b900457d27c36d677','excluded whole campaign zero counts'),('21545ee6298f49b985eeed3b6468d6b9','excluded whole campaign zero counts'),('de931355f2f14fadb317029a0278570b','accepted complete campaign'),('d1cbe245a1d941518bfae07c6a2c1497','excluded whole timeout offline zero counts'),('3a68f627409b477f870344f8d71920bd','accepted complete offline'),('f1b03eebd2cf4bcfb49a9ecfa34409a5','excluded whole campaign zero counts'),('5d45843c5261482da660d3c9dfaa6ec8','excluded whole campaign zero counts'),('d80c74b9bb9f4833bafe32840dabc816','accepted complete campaign'),('b5a6e14462a6485a9249c788f4db99b7','accepted complete offline')]
def main():
 prior_path=ROOT/'specs/001-composite-subscriptions/briefs/review/T050-R-P10/B05-accounting.json';prior=read(prior_path)
 plan=read(ROOT/'specs/001-composite-subscriptions/briefs/review/T050-closure/post-B06-corrective-plan.json')
 assigned=['R16','R17','R18','R19'];pf={f['id']:f for f in plan['families']}
 assert plan['batches']['B06']==['P11','P12'] and plan['packets']['P11']+plan['packets']['P12']==assigned
 for f in prior['remaining_finite_ledger']:assert f==pf[f['id']]
 ledger=[f for f in prior['remaining_finite_ledger'] if f['id'] not in assigned]
 callers=sorted({(c['path'],c['caller']) for f in ledger for c in f['callers']})
 assoc=sorted({(c['path'],c['caller'],finding) for f in ledger for c in f['callers'] for finding in c['findings']})
 members=sorted({(f['id'],c['path'],c['caller']) for f in ledger for c in f['callers']})
 packets=sorted({f['packet'] for f in ledger});batches=[b for b,ps in plan['batches'].items() if any(p in packets for p in ps)]
 assert [len(ledger),len(packets),len(batches),len(callers),len(assoc),len(members)]==[51,35,18,107,107,107]
 p11=HERE.parent/'T050-R-P11';p11e=read(p11/'evidence.json');p12e=read(HERE/'evidence.json')
 assert len(p11e['records'])==67 and len(p12e['records'])==74
 baseline=read(HERE.parent/'T050-R-P10/offline-failures.json');latest=read(HERE/'offline-failures.json');new={**read(p11/'expected_failures.json'),**read(HERE/'expected_failures.json')}
 assert len(baseline)==4802 and len(new)==16 and latest.keys()==baseline.keys()|new.keys()
 write(HERE/'B06-failure-reconciliation.json',{'baseline':str((HERE.parent/'T050-R-P10/offline-failures.json').relative_to(ROOT)),'inherited_count':len(baseline),'inherited_ids':sorted(baseline),'new':new,'changed':{},'unexpected':[],'lost':[],'canonical_reason_changes':{},'implementing_tasks':{'T052':sorted(new)},'inherited_task_ownership':'retained exactly in earlier accepted packet records','full_reason_source':str((HERE/'offline-failures.json').relative_to(ROOT))})
 # Reconstruct every runner-pinned input, including append-only brief versions.
 candidates=[p for d in [p11,HERE] for p in d.rglob('*') if p.is_file()]
 candidates += [ROOT/'tests/integration/test_composite_web_stored_decisions.py',ROOT/'tests/integration/test_composite_telegram_stored_review.py',ROOT/'specs/001-composite-subscriptions/briefs/T050-R-P11.md',ROOT/'specs/001-composite-subscriptions/briefs/T050-R-P12.md',STATE/'dependencies.json',STATE/'entry.json',ROOT/'.agents/skills/speckit-delegate/scripts/verification_runner.py']
 byhash={sha(p):p for p in candidates};brief_versions={}
 for packet in ['P11','P12']:
  p=ROOT/f'specs/001-composite-subscriptions/briefs/T050-R-{packet}.md';s=p.read_text()
  for text in [s,s.replace('- Status: accepted;','- Status: approved;')]:
   lines=text.splitlines(True)
   for end in range(1,len(lines)+1):
    prefix=''.join(lines[:end])
    for suffix in ['', '\n']:
     value=prefix+suffix;brief_versions[hashlib.sha256(value.encode()).hexdigest()]=value
 records=[]
 for rid,disposition in RUNS:
  d=Path.home()/'.local/state/shopvpn-verification'/rid
  m=read(d/'manifest.json');r=read(d/'result.json');review=read(d/'reviewed.json');notification=read(d/'notification.json')
  assert m['thread_id']=='mcp:launch:835147cbb00068d4e96950b3a0baae88de6aeee8e51b2467ebd3a34d3376cdf2'
  assert not r['source_changed'] and m['source']==r['source_after'] and m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
  inputs=[]
  for name,value in m['source']['files_sha256'].items():
   p=Path(name) if Path(name).is_absolute() else ROOT/name
   target=STATE/'input-versions'/rid/(p.relative_to(ROOT) if p.is_relative_to(ROOT) else Path('external')/p.name)
   target.parent.mkdir(parents=True,exist_ok=True)
   if p.exists() and sha(p)==value:shutil.copyfile(p,target)
   elif value in byhash:shutil.copyfile(byhash[value],target)
   elif value in brief_versions:target.write_text(brief_versions[value])
   else:raise AssertionError(('missing exact input version',rid,name,value))
   assert sha(target)==value;inputs.append({'original_path':name,'sha256':value,'preserved_version':str(target)})
  records.append({'run_id':rid,'run_dir':str(d),'disposition':disposition,'manifest':m,'result':r,'reviewed':review,'notification':notification,'logpath':str(d/'check.log'),'log_sha256':sha(d/'check.log'),'preserved_input_versions':inputs})
  for p in STATE.glob('*.json'):
   try:j=read(p)
   except (ValueError,OSError):continue
   if j.get('run_id')==rid and 'pending' in j.get('status','').lower():j['status']=disposition;j['reviewed_record']=str(d/'reviewed.json');write(p,j)
 assert len(records)==10
 write(HERE/'B06-settlement.json',{'status':'all10actual local runner records complete/reviewed/acknowledged; only final reporting turn active until end','runs':records,'runner_source_sha256':sha(ROOT/'.agents/skills/speckit-delegate/scripts/verification_runner.py'),'routing_cli':{'path':'/home/nojan/.t3/wsl-runtime/sha256-b46a4919aa31babac22d6741a6f5e1f75b0c20d1eaad8dcaaf60d783b7d06bf4/t3','base':'/home/nojan/.t3','old_wrapper_used':False},'callback_smoke_proof':str((p11/'smoke-proof.json').relative_to(ROOT)),'pending_checks':[],'pending_requests':[],'pending_delegations':[]})
 accounting={'status':'B06 accepted unsplit after containing P12 commit and settled report','overall_batch':81,'baseline_head':'2e209483ca3144942372582a9f7b83fe3cb717de','baseline_accounting':prior['baseline_accounting'],'prior_accounting_path':str(prior_path.relative_to(ROOT)),'prior_accounting_sha256':sha(prior_path),'completed_families':prior['completed_families']+assigned,'assigned_completed_families':assigned,'assigned_membership':{p:plan['packets'][p] for p in ['P11','P12']},'completed_packets':prior['completed_packets']+['P11','P12'],'completed_batches':prior['completed_batches']+['B06'],'remaining':{'families':len(ledger),'packets':len(packets),'planned_batches':len(batches),'distinct_primary_callers':len(callers),'finding_caller_associations':len(assoc),'family_caller_memberships':len(members)},'remaining_finite_ledger':ledger,'remaining_packets':{p:plan['packets'][p] for p in packets},'remaining_batches':{b:plan['batches'][b] for b in batches},'distinct_primary_callers_remaining':callers,'finding_associations_remaining':assoc,'family_memberships_remaining':members,'counts_derivation':'Filter only R16/R17/R18/R19 from immediately accepted B05 structured finite ledger; assert every prior family equals committed full plan; derive exact sets(path,caller),(path,caller,finding),(family,path,caller) and packet/batch membership. No blind subtraction.','packet_order':['P11 R16/R17','P12 R18/R19'],'packet_commits':{'P11':'d275e2a43941bd5d1ebd5581afad01ef088fb548','P12':'containing commit; immutable SHA in settled final source report'},'test_accounting':{'assigned_families':4,'distinct_named_callers':7,'new_primary_selector_effect_cases':16,'new_test_cases':41,'new_negative_cases':16,'new_positive_controls':25,'changed_historical_cases':0,'P11_reference_executions':31,'P11_new_cases':16,'P11_reused_dependency_executions':15,'P11_behavioral_kills':65,'P12_reference_executions':45,'P12_new_cases':25,'P12_reused_dependency_executions':20,'P12_behavioral_kills':72,'batch_reference_executions':76,'batch_reused_dependency_executions':35,'batch_behavioral_kills':137,'expanded_LM_lookup_mutation_variants':76,'replayed_unchanged_positive_order_mutation_mechanisms':61,'historical_mutation_execution_results_reused':0,'excluded_whole_campaigns':4,'excluded_whole_offlines':1,'excluded_acceptance_counts':0,'smoke_runs':1,'smoke_acceptance_counts':0,'accepted_complete_offlines':2,'P11_offline':read(p11/'full-run-review.json')['counts'],'P12_offline':read(HERE/'full-run-review.json')['counts'],'relative_B05_unchanged_failures':4802,'relative_B05_changed_reasons':0,'relative_B05_new_failures':16},'forecast':{'total_lower_likely_upper_batches':[24,24,25],'remaining_lower_likely_upper_batches':[18,18,19],'likely_total_packets':47,'upper_total_packets':50,'likely_remaining_packets':35,'upper_remaining_packets':38,'conditional_split_reasons':plan['estimate']['conditional_splits'],'reason':'B06 unsplit with exactly2accepted complete offlines. Eight execution partitions do not change packet/family membership or trim tests. Four incomplete campaigns and one timeout add attempts only. Separate closure/final verification additional and unauthorized; estimates authorize nothing.'},'preservation':read(HERE/'preservation-review.json'),'runs':[rid for rid,_ in RUNS],'splits':[],'unfinished_assigned':[],'pending':[],'bounds':'Original36/GAP01/C01-C21/R01-R15 retained within exact recorded bounds;R16-R19 now accepted only assigned LM callers/effects. Both WEB/DEDICATED primary-only allocation/log/completion-notification concerns remain. Composite any-position refusal required. T014/T016 concerns unwaived. Ordinary manual payment/full-renewal, unrelated topups, invite-only relationships/rewards, nonfixed/freeform exceptions unchanged. No production safeguards/parser/decoder/spec/contract/skill edits,T051-T053 implementation,push/reset/worktree/return bundle/closureaudit/T050completion. T192,T211-T214,broaderweb/authority/durability/live/payment/G-P/release gates remain separate. T050/T051-T053 unchecked. Stop after B06/81;latest supervisor steering also stops after81.'}
 write(HERE/'B06-accounting.json',accounting)
 # Keep machine-specific source invocation/review helpers and every external raw artifact indexed for return transfer.
 for n in ['launch.py','audit_offline.py']:shutil.copyfile(STATE/n,HERE/('local_'+n))
 directories=[Path.home()/'.local/state/shopvpn-verification'/rid for rid,_ in RUNS]+[STATE]
 for p in [p11,HERE]:
  directories.append(Path(read(p/'evidence.json')['logs']));directories.append(Path(read(p/'full-inputs.json')['diagnostics']))
 for p in [p11/'excluded-campaign-01',p11/'excluded-campaign-02',HERE/'excluded-campaign-01',HERE/'excluded-campaign-02']:
  j=read(p/'disposition.json');logs=j['logs'];directories += [Path(v) for v in logs] if isinstance(logs,list) else [Path(logs)]
 directories.append(Path(read(p11/'excluded-offline-01/full-inputs.json')['diagnostics']))
 files=sorted({p for d in directories for p in d.rglob('*') if p.is_file()})
 write(HERE/'B06-external-evidence-index.json',{'note':'New batch81 evidence only. Preserve all paths and bytes for eventual transfer; no bundle prepared. Historical index untouched.','roots':[str(p) for p in directories],'files':[{'path':str(p),'bytes':p.stat().st_size,'sha256':sha(p)} for p in files]})
 print('B06 finite remainder',accounting['remaining'],'records',len(records),'external files',len(files))
if __name__=='__main__':main()
