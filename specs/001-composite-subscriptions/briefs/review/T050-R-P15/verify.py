"""R23/R24 source-only campaign; independent intended ID and assertion validation."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_dedicated_selectors.py'
DEPS=['tests/integration/test_composite_dedicated_preparation.py']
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
 logs=Path(tempfile.mkdtemp(prefix='batch83-P15-campaign-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch83-P15-source-') as directory:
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
   xml=logs/(name+'.xml');cmd=[sys.executable,'-m','pytest',PACKET,*(DEPS if name=='reference' else []),*(['-k', 'owner_self or owner_external'] if name.startswith('owner_') else ['-k',name.split('_',1)[0]] if name not in ('production','reference') else []),'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
   proc=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=180)
   (logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
   tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_dedicated_selectors::' in x]
   assert (len(packet_ids)==42 if name in ('production','reference') else len(packet_ids)==(12 if name.startswith('owner_') else 6)) and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership if name in ('production','reference') else set(packet_ids)<=set(membership)
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    expected={f'tests.integration.test_composite_dedicated_selectors::test_dedicated_selectors[{m}-{e}]' for e in ['continue','token','owner_self','owner_external','selfok','externalok','externalno'] for m in ['request','later']}
    assert proc.returncode==1 and set(failed_ids)==expected and all('composite stored preparation reached FSM/remote/write/markup/finalizer' in msg for msg in messages),(name,proc.stdout)
    (HERE/'production-failures.json').write_text(json.dumps(dict(zip(failed_ids,messages)),indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==70,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) for m in messages),(name,proc.stdout,proc.stderr)
    entry,kind=name.split('_',1)
    entries=['owner_self','owner_external'] if entry=='owner' else [entry]
    negative='composite stored preparation reached FSM/remote/write/markup/finalizer'
    marker='legacy'
    if kind in ('omit','request_omit','later_omit','late'):
     marker='later' if kind=='later_omit' else 'request';allowed=[negative]
    elif kind.startswith('reason_'):
     marker=kind.removeprefix('reason_');allowed=['explicit stored preparation composite reason']
    elif kind.startswith('strict_'):
     marker={'strict_legacy':'legacy','strict_missing':'None','strict_unrelated':'unrelated','strict_nonfixed':'nonfixed'}[kind]
     allowed=['continue exact FSM-before-prompt order','token identity/write/FSM/prompt order','exact nominated owner persistence','dedicated decision clear or markup before finalizer','external reject write/edit/FSM/notice order']
    else:
     rules={
      'continue_request':['assert (','assert {'], 'continue_state':['assert (','assert '], 'continue_prompt':['assert '],
      'token_username':['exact stored token username request'], 'token_value':['exact stored token username request'], 'token_target':['exact stored token username request'],
      'token_fsm':['assert '], 'token_state':['assert '], 'token_prompt':['assert '],
      'owner_value':['exact nominated owner persistence'], 'owner_target':['exact nominated owner persistence'],
      'owner_fsm':['assert '], 'owner_state':['assert '], 'owner_recipient':['assert '], 'owner_self_callback':['assert '], 'owner_prompt':['assert '], 'owner_callback':['assert '],
      'selfok_no_clear':['dedicated decision clear or markup before finalizer'], 'externalok_no_markup':['dedicated decision clear or markup before finalizer'],
      'externalno_owner':['assert '], 'externalno_request':['assert '], 'externalno_state':['assert '], 'externalno_recipient':['assert '],
      'continue_prompt_before_state':['continue exact FSM-before-prompt order'], 'token_fsm_before_write':['token identity/write/FSM/prompt order'],
      'owner_notice_before_write':['exact nominated owner persistence'], 'externalno_edit_before_write':['external reject write/edit/FSM/notice order']}
     allowed=['exact dedicated finalizer arguments state ordering'] if '_finalizer_' in name else rules[name]
    for e in entries:
     # One owner payload mutation affects only its relevant branch; admission mutations affect both.
     if entry=='owner' and kind not in ('omit','request_omit','later_omit','late') and not kind.startswith(('reason_','strict_')):continue
     case='test_dedicated_selectors['+marker+'-'+e+']'
     assert any(case in i and any(reason in msg for reason in allowed) for i,msg in zip(failed_ids,messages)),(name,failed_ids,messages)
    if entry=='owner' and kind not in ('omit','request_omit','later_omit','late') and not kind.startswith(('reason_','strict_')):
     assert any('test_dedicated_selectors[legacy-owner_' in i and any(reason in msg for reason in allowed) for i,msg in zip(failed_ids,messages)),(name,failed_ids,messages)
    if kind in ('omit','late'):
     for e in entries:
      assert any('test_dedicated_selectors[later-'+e+']' in i and negative in msg for i,msg in zip(failed_ids,messages)),(name,failed_ids,messages)
   evidence['records'].append({'name':name,'disposition':'declared_missing_T053' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_sources_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
