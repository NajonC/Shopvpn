"""R20/R21 source-only campaign with intended ID/assertion acceptance per mutation."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_stored_termination.py'
DEPS=['tests/integration/test_composite_telegram_termination.py']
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
 logs=Path(tempfile.mkdtemp(prefix='batch82-P13-campaign-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch82-P13-source-') as directory:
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
   xml=logs/(name+'.xml');cmd=[sys.executable,'-m','pytest',PACKET,*(DEPS if name=='reference' else []),'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
   proc=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=180)
   (logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
   tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_stored_termination::' in x]
   assert len(packet_ids)==20 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    expected={f'tests.integration.test_composite_stored_termination::test_stored_termination[{m}-{e}]' for e in ['reject','payreject','reason_payment_rejected','cancel'] for m in ['request','later']}
    assert proc.returncode==1 and set(failed_ids)==expected and all('composite termination reached own FSM/SQL/audit/prompt/notice' in msg for msg in messages),(name,proc.stdout)
    (HERE/'production-failures.json').write_text(json.dumps(dict(zip(failed_ids,messages)),indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==45,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) for m in messages),(name,proc.stdout,proc.stderr)
    entry,kind=name.split('_',1);entry='reason_payment_rejected' if entry=='reason' else entry
    marker='legacy'
    negative='composite termination reached own FSM/SQL/audit/prompt/notice'
    if kind in ('omit','request_omit','later_omit','late'):
     marker='later' if kind=='later_omit' else 'request';allowed=[negative]
    elif kind.startswith('reason_'):
     marker=kind.removeprefix('reason_');allowed=['explicit termination composite refusal',negative] # callbacks alert; resumed message refusal is also the only permitted prompt
    elif kind.startswith('strict_'):
     marker={'strict_legacy':'legacy','strict_missing':'None','strict_unrelated':'unrelated'}[kind]
     allowed=['reject data before state before prompt','exact termination status reason reviewer target']
    else:
     reasons={
      'reject_id':['exact reject entry selector/status'],'reject_status':['exact reject entry selector/status'],
      'payreject_id':['exact reject entry selector/status'],'payreject_status':['exact reject entry selector/status'],
      'reason_target':['exact termination status reason reviewer target'],'reason_status':['exact termination status reason reviewer target'],
      'reason_actor':['exact termination status reason reviewer target'],'reason_value':['exact termination status reason reviewer target'],
      'reason_clear':['reason clear before reject before audit before publication'],'reason_recipient':['exact rejection customer publication'],
      'cancel_target':['exact termination status reason reviewer target'],'cancel_actor':['exact termination status reason reviewer target'],
      'cancel_clear':['cancel SQL before requester clear before audit notice list'],'cancel_recipient':['exact cancel recipient notice'],
      'cancel_fsm_owner':['termination sibling FSM retained'],'reject_prompt_before_state':['reject data before state before prompt'],
      'payreject_prompt_before_state':['reject data before state before prompt'],'reason_notice_before_sql':['reason clear before reject before audit before publication'],
      'cancel_notice_before_sql':['cancel SQL before requester clear before audit notice list'],
      'reason_audit_actor':['assert ((6102,'],'reason_audit_action':['wrong_action'],
      'cancel_audit_actor':['assert ((6102,'],'cancel_audit_action':['wrong_action'],
      'reason_menu_omit':['reason clear before reject before audit before publication'],'cancel_menu_omit':['cancel SQL before requester clear before audit notice list'],
      'reason_publication_value':['exact rejection customer publication'],'reason_sql_before_clear':['reason clear before reject before audit before publication'],
      'cancel_list_omission':['coherent remaining open requests menu'],'cancel_audit_before_clear':['cancel SQL before requester clear before audit notice list']}
     allowed=reasons[name]
    case='test_stored_termination['+marker+'-'+entry+']'
    assert any(case in i and any(reason in msg for reason in allowed) for i,msg in zip(failed_ids,messages)),(name,failed_ids,messages)
    if kind in ('omit','late'):
     assert any('test_stored_termination[later-'+entry+']' in i and negative in msg for i,msg in zip(failed_ids,messages)),(name,failed_ids,messages)
   evidence['records'].append({'name':name,'disposition':'declared_missing_T053' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_sources_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
