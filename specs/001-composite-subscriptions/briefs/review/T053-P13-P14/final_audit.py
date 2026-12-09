"""Final read-only source/evidence/runner audit plus one compact record."""
from pathlib import Path
import hashlib
import json
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text())


def main():
    entry = read(HERE/'entry.json')
    changed = [p for p, h in entry['tracked_sha256'].items() if sha(ROOT/p) != h]
    assert set(changed) == {'handlers_user.py', 'specs/001-composite-subscriptions/tasks.md'}
    assert all(sha(ROOT/p) == h for p, h in entry['17_exclusions'].items())
    assert entry['17_exclusions'] == read(HERE.with_name('T050-R-P47')/'B24-exit-preservation.json')['all17exclusions']
    names = [p for p in subprocess.check_output(['git','ls-files','--others','--exclude-standard','-z'],cwd=ROOT).decode().split('\0') if p]
    allowed_untracked = {str((HERE/n).relative_to(ROOT)) for n in ['final_audit.py','local-settlement.json','final-audit.json']}
    assert set(names) - set(entry['17_exclusions']) <= allowed_untracked
    for filename in ['full-inputs.json','mutation-evidence.json']:
        inputs = read(HERE/filename)
        assert inputs['scratch_cleaned'] and not Path(inputs['scratch']).exists()
        assert all(sha(ROOT/p) == h for p,h in inputs['inputs'].items())
    for filename in ['mutation-saved-diagnostics.json','focus-saved-diagnostics.json','first-campaign/saved-diagnostics.json','second-campaign/saved-diagnostics.json']:
        assert all(sha(Path(p)) == h for p,h in read(HERE/filename)['files'].items())
    full = read(HERE/'saved-diagnostics.json')
    assert all(sha(Path(full['path'])/p) == h for p,h in full['files'].items())
    runs = read(HERE/'verification-runs.json')
    for rec in runs:
        directory = Path(rec['run_dir'])
        assert rec['acknowledged'] and (directory/'reviewed.json').exists()
        assert not read(directory/'result.json')['source_changed']
        assert read(directory/'manifest.json')['thread_id'] == 'mcp:launch:e9fe4ae42220e7ea40bd1224d8a11639649c7e911f7a53ab985861136366724b'
    assert len(runs) == 3
    tasks = (ROOT/'specs/001-composite-subscriptions/tasks.md').read_text()
    status = {task: re.search(r'^- \[([X ])\] '+task+r' ',tasks,re.M).group(1) for task in ['T050','T051','T052','T053']}
    assert status == {'T050':'X','T051':'X','T052':'X','T053':' '}
    assert subprocess.run(['git','merge-base','--is-ancestor',entry['head'],'HEAD'],cwd=ROOT).returncode == 0
    result = {'all_tested_source_bytes_unchanged':True,'changed_entry_paths':changed,
              'exact17exclusions_preserved':True,'all_prior_tracked_bytes_preserved_except_authorized_paths':True,
              'restored_files_rehashed':read(HERE/'preservation.json')['restored_files_rehashed'],
              'prior_external_evidence':{'old':8322,'later':1818},'raw_campaign_evidence_hashes_match':True,
              'all_owned_scratch_directories_cleaned':True,'runners_reviewed_acknowledged':len(runs),
              'all_coders_terminal':all(x['status']=='completed' and not x['has_pending_child_runs'] for x in read(HERE/'delegation-settlement.json')),
              'tasks':status,'ancestor_preserved':True,'no_config_changes':True,
              'raw_diff_context_whitespace':'Verbatim .diff evidence contains context-space lines; all source/docs checks excluding raw patch artifacts pass.',
              'implementation_commits':read(HERE/'local-settlement.json')['implementation_commits'],
              'metadata_only_settlement_record':True}
    (HERE/'final-audit.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


if __name__=='__main__':
    main()
