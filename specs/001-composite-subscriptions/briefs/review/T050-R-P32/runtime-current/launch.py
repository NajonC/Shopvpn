"""Approved transient-service launch; installed runner owns deadline/wait/notification."""
from pathlib import Path
import datetime,hashlib,json,os,select,subprocess,sys,resource
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');SOURCE=Path(__file__).resolve().parent
BASE=Path('/home/nojan/.local/state/shopvpn-batch91-runtime-20261203')
THREAD='mcp:launch:925df0fd5c959de18b95370a6002dd6b8e8c1b1874401d5652e2d039069744f7'
packet,kind=sys.argv[1:];assert packet in ('P31','P32') and kind in ('campaign','full')
folder=BASE/(packet+'-'+kind+'-launch');folder.mkdir();unit=f'shopvpn-batch91-current-{packet.lower()}-{kind}.service'
runner=ROOT/'.agents/skills/speckit-delegate/scripts/verification_runner.py';relative=str(SOURCE.relative_to(ROOT))
cmd=[str(ROOT/'.venv/bin/python'),str(runner),'start','--label',f'batch91 {packet} current-runtime {kind}','--thread',THREAD,'--t3',str(BASE/'t3-quiet'),'--t3-base-dir','/home/nojan/.t3','--timeout','1800','--kill-grace','15']
original='specs/001-composite-subscriptions/briefs/review/T050-R-'+packet
for f in [relative+'/snapshot_runner.py',relative+'/runtime_identity.py',relative+'/launch.py',str(BASE/'runtime-baseline.json'),original+'/verify.py',original+'/variants.py',original+'/full.py',original+'/full-config.json',original+'/expected_failures.json','tests/integration/test_composite_selected_extra_'+('poll.py' if packet=='P31' else 'admin.py')]:cmd+=['--source-file',f]
cmd+=['--',str(ROOT/'.venv/bin/python'),relative+'/snapshot_runner.py',packet,kind]
record={'command':cmd,'cwd':str(ROOT),'launcher_pid':os.getpid(),'launcher_cgroup':Path('/proc/self/cgroup').read_text(),'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'nofile':resource.getrlimit(resource.RLIMIT_NOFILE),'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()};assert record['nofile']==(1048576,1048576) and unit in record['launcher_cgroup'] and 't3code-codex-' not in record['launcher_cgroup'];(folder/'launch-record.json').write_text(json.dumps(record,indent=2)+'\n')
p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True);(folder/'launch.stdout').write_text(p.stdout);(folder/'launch.stderr').write_text(p.stderr)
if p.returncode:raise SystemExit(p.returncode)
data=json.loads(p.stdout);record.update(data);record['worker_cgroup']=Path(f'/proc/{data["worker_pid"]}/cgroup').read_text();assert unit in record['worker_cgroup'] and 't3code-codex-' not in record['worker_cgroup'];(folder/'launch-record.json').write_text(json.dumps(record,indent=2)+'\n');print(p.stdout,flush=True)
fd=os.pidfd_open(data['worker_pid']);select.select([fd],[],[]);os.close(fd);record['worker_exited_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();(folder/'launch-record.json').write_text(json.dumps(record,indent=2)+'\n')
