"""R14/R15 source-only campaign with intended ID/assertion acceptance per mutation."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_approval_request_selectors.py'
DEPS=['tests/integration/test_composite_payment_approval_callers.py']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 baseline=[(ROOT/p).read_text() for p in SOURCES];v=list(variants(*baseline))
 assert len({t[0] for t in v})==len(v)
 for name,*texts in v:
  for s in texts:ast.parse(s)
 paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+[PACKET]
 pins={p:sha(ROOT/p) for p in set(paths) if p and Path(p).suffix=='.py' and (ROOT/p).is_file()}
 pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
 logs=Path(tempfile.mkdtemp(prefix='batch80-P10-campaign-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch80-P10-source-') as directory:
  owned=Path(directory);scratch=owned/'source';scratch.mkdir();evidence['scratch']=str(owned)
  for rel in set(paths):
   p=Path(rel)
   if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
   dest=scratch/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
  for p in ['miniapp/static','admin_panel/static']:(scratch/p).mkdir(parents=True,exist_ok=True)
  env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1');membership=None
  for name,*texts in [('production',*baseline)]+v:
   for p,s in zip(SOURCES,texts):(scratch/p).write_text(s)
   xml=logs/(name+'.xml');cmd=[sys.executable,'-m','pytest',PACKET,*(DEPS if name=='reference' else []),'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
   proc=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=180)
   (logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
   tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_approval_request_selectors::' in x]
   assert len(packet_ids)==15 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    expected={f'tests.integration.test_composite_approval_request_selectors::test_approval_selectors[{e}-none-{m}]' for e,m in [('web','request'),('telegram','request'),('telegram','later')]}
    assert proc.returncode==1 and set(failed_ids)==expected and all('composite approval selector reached own payment claim' in m for m in messages),(name,proc.stdout)
    (HERE/'production-failures.json').write_text(json.dumps(dict(zip(failed_ids,messages)),indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==36,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) for m in messages),(name,proc.stdout,proc.stderr)
    entry='web' if name.startswith(('web_','C04_')) else 'telegram'
    kind=name.split('_',1)[1];marker='legacy';mode='dedicated'
    reasons={'claim_target':'selected approval claim persisted before audit','claim_actor':'selected approval claim persisted before audit',
     'audit_actor':'exact approval audit actor action request price','audit_action':'exact approval audit actor action request price','audit_request':'exact approval audit actor action request price',
     'fsm_owner':'approval notice must observe persisted requester FSM','fsm_request':'approval notice must observe persisted requester FSM','fsm_state':'approval notice must observe persisted requester FSM',
     'recipient':'approval recipient','notice_before_fsm':'approval notice must observe persisted requester FSM',
     'audit_before_claim':'selected approval claim persisted before audit','finalizer_before_audit':'selected approval audit persisted before real finalizer'}
    if kind in ('omit','request_omit','late'):
     marker='request';mode='none';reason='composite approval selector reached own payment claim'
    elif kind=='later_omit':marker='later';mode='none';reason='composite approval selector reached own payment claim'
    elif kind.startswith('reason_'):
     marker=kind.removeprefix('reason_');mode='none';reason='explicit '+('web' if entry=='web' else 'Telegram')+' approval selector composite refusal'
    elif kind=='strict':reason='ordinary web approval selector permitted' if entry=='web' else 'ordinary approval selector permitted'
    else:
     reason=reasons[kind]
     if kind=='finalizer_before_audit':mode='none'
     if entry=='telegram' and kind in ('fsm_owner','fsm_request','fsm_state'):reason='assert'
    assert any('test_approval_selectors['+entry+'-'+mode+'-'+marker+']' in i and reason in m for i,m in zip(failed_ids,messages)),(name,failed_ids,messages)
    if name=='telegram_omit' or name=='telegram_late':
     assert any('test_approval_selectors[telegram-none-later]' in i and 'composite approval selector reached own payment claim' in m for i,m in zip(failed_ids,messages))
   evidence['records'].append({'name':name,'disposition':'declared_missing_T052' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_sources_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
