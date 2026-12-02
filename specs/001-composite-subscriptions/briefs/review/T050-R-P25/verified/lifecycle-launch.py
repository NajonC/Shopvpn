"""Batch88 launch containment only; installed runner owns checking and notification."""
from pathlib import Path
import os,subprocess,json,select,hashlib,datetime,signal
HERE=Path(__file__).resolve().parent
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn')
runner=ROOT/'.agents/skills/speckit-delegate/scripts/verification_runner.py'
fresh='specs/001-composite-subscriptions/briefs/review/T050-R-P25/verified'
cmd=[str(ROOT/'.venv/bin/python'),str(runner),'start','--label','batch88 P25 corrected environment complete offline','--thread','mcp:launch:925df0fd5c959de18b95370a6002dd6b8e8c1b1874401d5652e2d039069744f7','--t3',str(HERE.parent/'t3-quiet'),'--t3-base-dir','/home/nojan/.t3','--timeout','1800','--kill-grace','15']
for f in ['tests/integration/test_composite_selected_direct_renewal.py',fresh+'/full.py',fresh+'/full-config.json',fresh+'/expected_failures.json']:cmd+=['--source-file',f]
cmd+=['--',str(ROOT/'.venv/bin/python'),fresh+'/full.py']
record={'nofile':__import__('resource').getrlimit(__import__('resource').RLIMIT_NOFILE),'command':cmd,'cwd':str(ROOT),'launcher_pid':os.getpid(),'launcher_cgroup':Path('/proc/self/cgroup').read_text(),'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
(HERE/'launch-record.json').write_text(json.dumps(record,indent=2))
p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True)
(HERE/'launch.stdout').write_text(p.stdout);(HERE/'launch.stderr').write_text(p.stderr)
if p.returncode:raise SystemExit(p.returncode)
a=json.loads(p.stdout);record.update(a);record['worker_cgroup']=Path(f'/proc/{a["worker_pid"]}/cgroup').read_text();assert 't3code-codex-' not in record['worker_cgroup'];assert 'shopvpn-batch88-p25-verified.service' in record['worker_cgroup']
(HERE/'launch-record.json').write_text(json.dumps(record,indent=2));print(p.stdout,flush=True)
# This is a blocking OS completion observation, not status polling or another check.
fd=os.pidfd_open(a['worker_pid']);select.select([fd],[],[]);os.close(fd)
record['worker_exited_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();(HERE/'launch-record.json').write_text(json.dumps(record,indent=2))
