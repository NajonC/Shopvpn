"""Final independent reconciliation, preservation and runner settlement audit."""
from pathlib import Path
import json,os,subprocess,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
for name in ['reconcile.py','preserve.py','preserve_extra.py']:
    subprocess.run([sys.executable,'-B',str(HERE/name)],cwd=ROOT,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),check=True)
runs=json.loads((HERE/'verification-runs.json').read_text())
for rid in ['bb7f7db2316348e9a7677ddccb584def','4c75d4a16d0b42da93b538d6c3628eac']:
    row=runs[rid]
    path=Path(row['run_dir']);result=json.loads((path/'result.json').read_text())
    assert result['outcome']=='passed' and result['exit_code']==0 and not result['source_changed']
    assert (path/'reviewed.json').is_file(),path
print('FINAL INDEPENDENT AUDIT PASSED',flush=True)
