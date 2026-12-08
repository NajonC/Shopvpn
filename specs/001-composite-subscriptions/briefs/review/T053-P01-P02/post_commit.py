"""Read-only final branch/source/working-tree and settled-evidence verification."""
from pathlib import Path
import hashlib
import json
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text())

if __name__=='__main__':
    entry=read(HERE/'entry.json')
    assert subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip()=='001-composite-subscriptions-impl'
    assert subprocess.run(['git','merge-base','--is-ancestor',entry['head'],'HEAD'],cwd=ROOT).returncode==0
    assert subprocess.check_output(['git','diff'],cwd=ROOT,text=True)==subprocess.check_output(['git','diff','--cached'],cwd=ROOT,text=True)==''
    status=subprocess.check_output(['git','ls-files','--others','--exclude-standard','-z'],cwd=ROOT).decode().split('\0')
    assert {p for p in status if p}==set(entry['17_exclusions'])
    assert all(sha(ROOT/p)==h for p,h in entry['17_exclusions'].items())
    allowed={'miniapp/server.py','specs/001-composite-subscriptions/tasks.md'}
    changed={p for p,h in entry['tracked_sha256'].items() if sha(ROOT/p)!=h}
    assert changed<=allowed
    inputs=read(HERE/'full-inputs.json')
    assert all(sha(ROOT/p)==h for p,h in inputs['inputs'].items())
    for packet in ['P01','P02']:
        assert all(sha(ROOT/p)==h for p,h in read(HERE/f'{packet}-delegation-snapshot.json')['protected'].items())
    for row in read(HERE/'runner-settlement.json').values():
        run=Path(row['run_dir']);assert (run/'reviewed.json').is_file() and (run/'result.json').is_file()
        assert row['acknowledged']
    assert all(row['status']=='completed' and not row['hasPendingChildRuns'] for row in read(HERE/'delegation-settlement.json'))
    tasks=(ROOT/'specs/001-composite-subscriptions/tasks.md').read_text()
    for task in ['T050','T051','T052']:assert f'- [X] {task} ' in tasks
    assert '- [ ] T053 ' in tasks
    result={'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'branch':'001-composite-subscriptions-impl','tracked_clean':True,
            'exact17preserved_untracked':True,'tested_source_unchanged':True,
            'all_coders_and_verification_runners_settled':True,
            'T050':'[X]','T051':'[X]','T052':'[X]','T053':'[ ]'}
    print(json.dumps(result))
