"""Batch96-owned approved lifecycle; service keeps runner outside Codex scope."""
from pathlib import Path
import datetime,hashlib,json,os,resource,select,subprocess,sys
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');BASE=Path('/home/nojan/.local/state/shopvpn-batch97-20261204')
THREAD='mcp:launch:2fb5a87bdeaace7b76417a5a6157daaf0c0f6e9ffa5bb846a036bfd96ab0e5ed'
packet,kind=sys.argv[1:3];suffix=sys.argv[3] if len(sys.argv)>3 else "";assert packet in ('P43','P44') and kind in ('campaign','full')
folder=BASE/(packet+'-'+kind+'-launch'+suffix);folder.mkdir();unit=f'shopvpn-batch97-{packet.lower()}-{kind}'+suffix+'.service';relative='specs/001-composite-subscriptions/briefs/review/T050-R-'+packet
cmd=[str(ROOT/'.venv/bin/python'),str(ROOT/'.agents/skills/speckit-delegate/scripts/verification_runner.py'),'start','--label',f'batch97 {packet} {kind}','--thread',THREAD,'--t3',str(BASE/'t3-quiet'),'--t3-base-dir','/home/nojan/.t3','--timeout','1800','--kill-grace','15']
files=[relative+'/'+f for f in (['verify.py','variants.py'] if kind=='campaign' else ['full.py','full-config.json','expected_failures.json'])]
files+=['specs/001-composite-subscriptions/briefs/review/T050-R-P34/variants.py','specs/001-composite-subscriptions/briefs/review/T050-R-P42/variants.py','tests/integration/'+('test_composite_abangateway_admin.py' if packet=='P43' else 'test_composite_blupal_maintenance.py'),str(Path(__file__).relative_to(ROOT)),str(BASE/'runtime-baseline.json'),'specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py']
for f in files:cmd+=['--source-file',f]
cmd+=['--',str(ROOT/'.venv/bin/python'),relative+('/verify.py' if kind=='campaign' else '/full.py')]
record={'command':cmd,'cwd':str(ROOT),'launcher_pid':os.getpid(),'launcher_cgroup':Path('/proc/self/cgroup').read_text(),'launcher_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'nofile':resource.getrlimit(resource.RLIMIT_NOFILE),'started_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
(folder/'preflight-record.json').write_text(json.dumps(record,indent=2)+'\n')
assert record['nofile']==(1048576,1048576) and unit in record['launcher_cgroup'] and 't3code-codex-' not in record['launcher_cgroup'];(folder/'launch-record.json').write_text(json.dumps(record,indent=2)+'\n')
p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True);(folder/'launch.stdout').write_text(p.stdout);(folder/'launch.stderr').write_text(p.stderr)
if p.returncode:raise SystemExit(p.returncode)
data=json.loads(p.stdout);record.update(data);record['worker_cgroup']=Path(f'/proc/{data["worker_pid"]}/cgroup').read_text();assert unit in record['worker_cgroup'] and 't3code-codex-' not in record['worker_cgroup'];(folder/'launch-record.json').write_text(json.dumps(record,indent=2)+'\n');print(p.stdout,flush=True)
fd=os.pidfd_open(data['worker_pid']);select.select([fd],[],[]);os.close(fd);record['worker_exited_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat();(folder/'launch-record.json').write_text(json.dumps(record,indent=2)+'\n')
