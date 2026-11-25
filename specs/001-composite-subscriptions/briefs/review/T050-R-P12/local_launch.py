import json,pathlib,subprocess,sys
root=pathlib.Path('/home/nojan/projects/shopvpn-develop/Shopvpn');packet,mode,label=sys.argv[1:4]
here=root/f'specs/001-composite-subscriptions/briefs/review/T050-R-{packet}'
test={'P11':'test_composite_web_stored_decisions.py','P12':'test_composite_telegram_stored_review.py'}[packet]
files=[root/'tests/integration'/test,here/('verify.py' if mode=='campaign' else 'full.py'),root/f'specs/001-composite-subscriptions/briefs/T050-R-{packet}.md',pathlib.Path(__file__).parent/'dependencies.json']
files += [here/'variants.py'] if mode=='campaign' else [here/'full-config.json',here/'expected_failures.json',here/'review_then_full.py',here/'evidence.json',here/'variants.py',here/'accepted-campaign.json']
cmd=[str(root/'.venv/bin/python'),str(root/'.agents/skills/speckit-delegate/scripts/verification_runner.py'),'start','--label',label,'--timeout','1800','--kill-grace','15','--thread','mcp:launch:835147cbb00068d4e96950b3a0baae88de6aeee8e51b2467ebd3a34d3376cdf2','--t3','/home/nojan/.t3/wsl-runtime/sha256-b46a4919aa31babac22d6741a6f5e1f75b0c20d1eaad8dcaaf60d783b7d06bf4/t3','--t3-base-dir','/home/nojan/.t3']
for p in files:cmd+=['--source-file',str(p)]
cmd+=['--',str(root/'.venv/bin/python'),str(here/('verify.py' if mode=='campaign' else 'review_then_full.py'))]
r=subprocess.run(cmd,cwd=root,capture_output=True,text=True);print(r.stdout,r.stderr,flush=True)
if r.returncode:sys.exit(r.returncode)
j=json.loads(r.stdout);j['command']=cmd;j['status']='pending callback';(pathlib.Path(__file__).parent/(j['run_id']+'-pending.json')).write_text(json.dumps(j,indent=2)+'\n')
