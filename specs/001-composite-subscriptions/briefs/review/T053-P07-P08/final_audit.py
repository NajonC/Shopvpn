"""Final independent raw-data reconciliation and full preservation audit."""
from pathlib import Path
import json
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
for name in ['reconcile.py', 'preserve.py', 'preserve_extra.py']:
    subprocess.run([sys.executable,'-B',str(HERE/name)],cwd=ROOT,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),check=True)
runs = json.loads((HERE/'verification-runs.json').read_text())
for rid,row in runs.items():
    if not row.get('accepted_for_final_tree',True) or not (row['type']=='full8partition' or row['type'].startswith('realproductionmutations')):
        continue
    path = Path(row['run_dir'])
    result = json.loads((path/'result.json').read_text())
    assert result['outcome']=='passed' and result['exit_code']==0 and not result['source_changed']
    assert (path/'reviewed.json').is_file(),path
print('FINAL INDEPENDENT AUDIT PASSED',flush=True)
