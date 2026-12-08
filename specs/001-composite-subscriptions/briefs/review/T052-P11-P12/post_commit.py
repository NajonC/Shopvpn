"""Read-only final checkout proof; writes its receipt outside the repository."""
from pathlib import Path
import hashlib
import importlib.util
import json
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text())
git=lambda *args:subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()

if __name__=='__main__':
    entry=read(HERE/'entry.json');accepted=read(HERE/'batch-acceptance.json')
    assert git('branch','--show-current')=='001-composite-subscriptions-impl'
    assert not git('diff','--name-only') and not git('diff','--cached','--name-only')
    untracked=subprocess.check_output(['git','ls-files','--others','--exclude-standard','-z'],cwd=ROOT).decode().split('\0')[:-1]
    assert set(untracked)==set(entry['17_exclusions']) and len(untracked)==17
    assert all(sha(ROOT/p)==h for p,h in entry['17_exclusions'].items())
    changed=[p for p,h in entry['tracked_sha256'].items() if sha(ROOT/p)!=h]
    assert set(changed)=={'handlers_user.py','specs/001-composite-subscriptions/tasks.md'}
    # Pin every source/test used by the complete offline execution.
    inputs=read(HERE/'full-inputs.json')
    for p,h in inputs['inputs'].items():
        actual=HERE/'full-attempt-config.json' if (ROOT/p)==HERE/'full-config.json' else ROOT/p
        assert sha(actual)==h,p
    tasks=(ROOT/'specs/001-composite-subscriptions/tasks.md').read_text()
    states={k:'[X]' if '- [X] '+k+' ' in tasks else '[ ]' for k in ['T050','T051','T052','T053']}
    assert states=={'T050':'[X]','T051':'[X]','T052':'[X]','T053':'[ ]'}
    assert read(HERE/'T052-closure-audit.json')['T052_checkbox']=='[X]'
    runners=read(HERE/'runner-settlement.json')
    for rid,r in runners.items():
        d=Path(r['run_dir']);assert (d/'reviewed.json').exists()
        assert read(d/'result.json')['finished_at'] and not read(d/'result.json')['source_changed']
        assert r['reviewed'] and r['acknowledged']
    assert read(HERE/'delegation-settlement.json')['all_settled']
    subprocess.run(['git','merge-base','--is-ancestor',entry['head'],'HEAD'],cwd=ROOT,check=True)
    p12=git('log','-1','--format=%H','--',str((HERE/'batch-acceptance.json').relative_to(ROOT)))
    assert p12==git('rev-parse','HEAD') and accepted['P11_commit']==git('rev-parse','HEAD^')
    spec=importlib.util.spec_from_file_location('batch6_full',HERE/'full.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    runtime=module.runtime();assert runtime['identity_sha256']==read(HERE/'runtime-baseline-batch5.json')['identity_sha256']
    output={'head':p12,'P11_commit':accepted['P11_commit'],'P12_commit':p12,'branch':entry['branch'],'tracked_working_tree_clean':True,'staging_clean':True,'untracked_count':17,'untracked_exclusions_match':True,'entry_tracked_paths_verified':len(entry['tracked_sha256']),'changed_authorized_entry_paths':sorted(changed),'all_tested_sources_and_tests_unchanged':True,'prior_evidence_and_restored_file_verification':read(HERE/'preservation.json'),'all_entry_commits_preserved':True,'all_coders_and_runners_settled':True,'reviewed_and_acknowledged_runner_ids':list(runners),'tasks':states,'runtime_identity':runtime['identity_sha256'],'no_extensions_yml':not (ROOT/'.specify/extensions.yml').exists(),'blockers':[],'terminal_marker':'BATCH_COMPLETE + T052_COMPLETE'}
    target=Path('/home/nojan/.local/state/shopvpn-t052-batch6-final.json');target.write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps(output))
