from pathlib import Path
import subprocess,os,json,select
H=Path(__file__).resolve().parent;R=Path('/home/nojan/projects/shopvpn-develop/Shopvpn')
cmd=[str(R/'.venv/bin/python'),str(R/'.agents/skills/speckit-delegate/scripts/verification_runner.py'),'start','--label','batch88 P25 partition0 FD observation ONLY','--thread','mcp:launch:925df0fd5c959de18b95370a6002dd6b8e8c1b1874401d5652e2d039069744f7','--t3',str(H.parent/'t3-quiet'),'--t3-base-dir','/home/nojan/.t3','--timeout','1800','--kill-grace','15']
for f in [H/'fdobserve.py',H/'diagnose.py',H/'launch.py']:cmd+=['--source-file',str(f)]
cmd+=['--',str(R/'.venv/bin/python'),str(H/'diagnose.py')]
p=subprocess.run(cmd,cwd=R,capture_output=True,text=True);(H/'launch.stdout').write_text(p.stdout);(H/'launch.stderr').write_text(p.stderr);assert p.returncode==0,p.stderr
a=json.loads(p.stdout);a['worker_cgroup']=Path(f'/proc/{a["worker_pid"]}/cgroup').read_text();assert 't3code-codex-' not in a['worker_cgroup'];(H/'launch-record.json').write_text(json.dumps(a,indent=2))
f=os.pidfd_open(a['worker_pid']);select.select([f],[],[]);os.close(f)
