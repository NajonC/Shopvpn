"""R16/R17 source-only campaign with intended ID/assertion acceptance per mutation."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_web_stored_decisions.py'
DEPS=['tests/integration/test_composite_web_request_decisions.py']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 baseline=[(ROOT/p).read_text() for p in SOURCES];v=list(variants(*baseline))
 assert len({t[0] for t in v})==len(v)
 for name,*texts in v:
  assert texts!=baseline,(name,'no-op')
  for s in texts:ast.parse(s)
 paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+[PACKET]
 pins={p:sha(ROOT/p) for p in set(paths) if p and Path(p).suffix=='.py' and (ROOT/p).is_file()}
 pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
 pins.update({p:sha(ROOT/p) for p in ['requirements.txt','requirements-dev.txt']})
 logs=Path(tempfile.mkdtemp(prefix='batch81-P11-campaign-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch81-P11-source-') as directory:
  owned=Path(directory);scratch=owned/'source';scratch.mkdir();evidence['scratch']=str(owned)
  for rel in set(paths):
   p=Path(rel)
   if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
   dest=scratch/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
  for p in ['miniapp/static','admin_panel/static']:(scratch/p).mkdir(parents=True,exist_ok=True)
  (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
  env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1');membership=None
  for name,*texts in [('production',*baseline)]+v:
   for p,s in zip(SOURCES,texts):(scratch/p).write_text(s)
   xml=logs/(name+'.xml');cmd=[sys.executable,'-m','pytest',PACKET,*(DEPS if name=='reference' or name.endswith('strict_nonfixed') else []),'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
   proc=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=180)
   (logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
   tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_web_stored_decisions::' in x]
   assert len(packet_ids)==16 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    expected={f'tests.integration.test_composite_web_stored_decisions::test_web_stored_decision[{e}-{m}]' for e in ['quote','reject','cancel'] for m in ['request','later']}
    assert proc.returncode==1 and set(failed_ids)==expected and all('composite stored decision reached own persistence/FSM/audit/notice' in m for m in messages),(name,proc.stdout)
    (HERE/'production-failures.json').write_text(json.dumps(dict(zip(failed_ids,messages)),indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==31,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) for m in messages),(name,proc.stdout,proc.stderr)
    if name.startswith('C03_'):entry='quote';kind=name.removeprefix('C03_')
    elif name.startswith('C16reject_'):entry='reject';kind=name.removeprefix('C16reject_')
    elif name.startswith('C16cancel_'):entry='cancel';kind=name.removeprefix('C16cancel_')
    else:entry,kind=name.split('_',1)
    marker='legacy';test='test_web_stored_decision'
    reasons={
     'target':'sibling retained','price':'exact decision target price panel methods reason actor','panel':'exact decision target price panel methods reason actor',
     'actor':'exact decision target price panel methods reason actor','methods':'exact decision target price panel methods reason actor',
     'status':'exact decision target price panel methods reason actor','reject_reason':'exact decision target price panel methods reason actor',
     'callback':'exact actionable quote callback','recipient':'exact decision recipient',
     'fsm_owner':'exact requester FSM clear','fsm_state':'exact requester FSM clear','fsm_data':'exact requester FSM clear',
     'audit_actor':'exact decision audit actor action request reason','audit_action':'exact decision audit actor action request reason','audit_request':'exact decision audit actor action request reason',
     'audit_before_persistence':'decision must persist before audit','notice_before_audit':'notice must observe persisted decision audit',
     'fsm_before_cancel':'cancellation must persist before FSM clear','audit_before_fsm':'FSM must clear before audit'}
    if kind in ('omit','request_omit','late','later_omit'):
     marker='later' if kind=='later_omit' else 'request';reason='composite stored decision reached own persistence/FSM/audit/notice'
    elif kind.startswith('reason_'):marker=kind.removeprefix('reason_');reason='explicit stored decision composite refusal'
    elif kind.startswith('strict_'):
     marker={'strict_legacy':'legacy','strict_missing':'None','strict_unrelated':'unrelated','strict_nonfixed':'nonfixed'}[kind]
     reason='permitted request decision'
     if kind=='strict_nonfixed':test='test_web_request_decision'
    else:reason=reasons[kind]
    case=test+'['+(marker+'-'+entry if kind=='strict_nonfixed' else entry+'-'+marker)+']'
    assert any(case in i and reason in m for i,m in zip(failed_ids,messages)),(name,failed_ids,messages)
    if kind in ('omit','late'):
     assert any('test_web_stored_decision['+entry+'-later]' in i and 'composite stored decision reached own persistence/FSM/audit/notice' in m for i,m in zip(failed_ids,messages))
   evidence['records'].append({'name':name,'disposition':'declared_missing_T052' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_sources_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
