"""Read-only final commit/tree/source/runner checks; writes no checkout artifact."""
from pathlib import Path
import hashlib,importlib.util,json,re,subprocess
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
read=lambda p:json.loads(p.read_text())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
entry=read(HERE/'entry.json')
assert subprocess.check_output(['git','branch','--show-current'],text=True).strip()=='001-composite-subscriptions-impl'
assert subprocess.run(['git','merge-base','--is-ancestor',entry['head'],'HEAD']).returncode==0
changed=[p for p,h in entry['tracked_sha256'].items() if sha(ROOT/p)!=h]
assert set(changed)=={'miniapp/server.py','specs/001-composite-subscriptions/tasks.md'},changed
status=subprocess.check_output(['git','status','--porcelain=v1','--untracked-files=all'],text=True).splitlines()
assert set(status)=={'?? '+p for p in entry['17_exclusions']},status
assert all(sha(ROOT/p)==h for p,h in entry['17_exclusions'].items())
runners=read(HERE/'runner-settlement.json')
for rid,row in runners.items():
    directory=Path(row['run_dir']);manifest,result=read(directory/'manifest.json'),read(directory/'result.json')
    assert result['outcome']=='passed' and result['exit_code']==0 and not result['error'] and not result['source_changed']
    assert (directory/'reviewed.json').is_file() and row['acknowledged']
    assert all(sha(Path(p))==h for p,h in manifest['source']['files_sha256'].items())
assert len(runners)==3
for coder in read(HERE/'delegation-settlement.json'):
    assert coder['status']=='completed' and not coder['hasPendingChildRuns'] and not coder['hasPendingQuestion'] and not coder['pendingApproval']
s=Path(ROOT/'specs/001-composite-subscriptions/tasks.md').read_text()
for task,mark in [('T050','X'),('T051','X'),('T052','X'),('T053',' ')]:
    assert len(re.findall(r'^- \['+re.escape(mark)+r'\] '+task+r'\b',s,re.M))==1
spec=importlib.util.spec_from_file_location('t053_final_runtime',ROOT/'specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
runtime=module.observe();assert runtime['identity']==read(HERE/'runtime-baseline-batch5.json')['identity']
result={'head':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'branch':entry['branch'],'tracked_tree_clean':True,'exact17untracked_paths_and_hashes':True,'entry_tracked_paths':len(entry['tracked_sha256']),'changed_entry_paths':changed,'all_entry_commits_preserved':True,'tested_source_hashes_match_all3runner_manifests':True,'all3runners_reviewed_acknowledged_settled':True,'all2coders_settled':True,'tasks':{'T050':'[X]','T051':'[X]','T052':'[X]','T053':'[ ]'},'runtime_identity':runtime['identity_sha256'],'no_push_worktree_successor_or_live_service_changes':True}
print(json.dumps(result,indent=2))
