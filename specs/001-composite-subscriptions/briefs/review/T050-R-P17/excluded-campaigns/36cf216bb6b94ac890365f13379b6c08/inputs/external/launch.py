import json,os,pathlib,subprocess,sys,shutil
root=pathlib.Path('/home/nojan/projects/shopvpn-develop/Shopvpn');packet,mode,label=sys.argv[1:4];here=root/f'specs/001-composite-subscriptions/briefs/review/T050-R-{packet}'
state=pathlib.Path(__file__).parent;thread='mcp:launch:a99f1f23db97aeb506f50f1893fb72208f478d50ab2e1e49c9d05927358e5ee5';t3='/home/nojan/.t3/wsl-runtime/sha256-a6795b4f70039126dd75f331d257cab061dee9a8097623b18a309d1d3257ff27/t3'
assert os.environ['T3CODE_THREAD_ID']==thread
precmd=[t3,'thread','show','--base-dir','/home/nojan/.t3',thread,'--messages','0','--json']
p=subprocess.run(precmd,capture_output=True,text=True);(state/f'{packet}-{mode}-preflight.json').write_text(json.dumps({'command':precmd,'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr},indent=2)+'\n');assert p.returncode==0,(p.stdout,p.stderr)
d=json.loads(p.stdout);assert d['thread']['threadId']==thread and not d['thread']['archived'];assert d['thread']['projectId']=='d00228be-da40-46d0-82a7-eafd18c238d0';assert d['thread']['branch']=='001-composite-subscriptions-impl' and d['thread']['worktreePath'] is None
files=[state/'entry-preservation.json',state/'dependencies.json',pathlib.Path(__file__),root/'.agents/skills/speckit-delegate/scripts/verification_runner.py',root/f'specs/001-composite-subscriptions/briefs/T050-R-{packet}.md']+list(here.glob('*.py'))
files+=[root/'tests/integration'/('test_composite_reseller_payment_later.py' if packet=='P17' else 'test_composite_reseller_settlement_later.py')]
if mode=='full':files += [here/n for n in ['full-config.json','expected_failures.json','evidence.json','accepted-campaign.json']]
cmd=[str(root/'.venv/bin/python'),str(root/'.agents/skills/speckit-delegate/scripts/verification_runner.py'),'start','--label',label,'--timeout','1800','--kill-grace','15','--thread',thread,'--t3',t3,'--t3-base-dir','/home/nojan/.t3']
for p in files:cmd+=['--source-file',str(p)]
cmd+=['--',str(root/'.venv/bin/python'),str(here/('verify.py' if mode=='campaign' else 'review_then_full.py'))]
r=subprocess.run(cmd,cwd=root,capture_output=True,text=True);print(r.stdout,r.stderr,flush=True);assert r.returncode==0
j=json.loads(r.stdout);j['command']=cmd;j['status']='pending callback';(state/(j['run_id']+'-pending.json')).write_text(json.dumps(j,indent=2)+'\n')
version=state/'input-versions'/j['run_id']
for p in files:
 dest=version/(p.relative_to(root) if p.is_relative_to(root) else pathlib.Path('external')/p.name);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest)
