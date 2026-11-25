"""R22 source-only campaign with intended ID/assertion acceptance per mutation."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_open_request_selectors.py'
DEPS=[f'tests/integration/test_composite_telegram_termination.py::test_termination[{marker}-{entry}]' for marker in ['legacy','None','unrelated'] for entry in ['reject','payreject','reason_rejected','reason_payment_rejected','cancel']]+['tests/integration/test_composite_telegram_termination.py::test_nonfixed_termination']+[f'tests/integration/test_composite_telegram_termination.py::test_native_termination[{entry}]' for entry in ['reject','payreject','reason_payment_rejected','cancel']]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 baseline=[(ROOT/p).read_text() for p in SOURCES];v=list(variants(*baseline))
 assert len({t[0] for t in v})==len(v)
 for name,*texts in v:
  assert texts!=(baseline if name=='reference' else v[0][1:]),(name,'no-op relative to clean reference')
  for s in texts:ast.parse(s)
 paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+[PACKET]
 pins={p:sha(ROOT/p) for p in set(paths) if p and Path(p).suffix=='.py' and (ROOT/p).is_file()}
 pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
 pins.update({p:sha(ROOT/p) for p in ['requirements.txt','requirements-dev.txt']})
 logs=Path(tempfile.mkdtemp(prefix='batch82-P14-campaign-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch82-P14-source-') as directory:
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
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_open_request_selectors::' in x]
   assert len(packet_ids)==5 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    expected={f'tests.integration.test_composite_open_request_selectors::test_open_request_selectors[{m}]' for m in ['request','later']}
    assert proc.returncode==1 and set(failed_ids)==expected and all('explicit composite open-row exclusion' in msg for msg in messages),(name,proc.stdout)
    (HERE/'production-failures.json').write_text(json.dumps(dict(zip(failed_ids,messages)),indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==25,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) for m in messages),(name,proc.stdout,proc.stderr)
    kind=name.removeprefix('menu_');marker='legacy'
    if kind in ('omit','request_omit','later_omit','reason'):
     marker='later' if kind=='later_omit' else 'request';allowed=['explicit composite open-row exclusion']
    elif kind=='late':marker='request';allowed=['composite exclusion before replace_admin_view publication']
    elif kind.startswith('strict_'):
     marker={'strict_legacy':'legacy','strict_missing':'None','strict_unrelated':'unrelated'}[kind];allowed=['ordinary mixed open menu permitted']
    elif kind in ('keyboard_unfiltered','keyboard_target','volume_omit'):
     marker='request' if kind=='keyboard_unfiltered' else 'legacy';allowed=['exact eligible rows before actionable keyboard']
    elif kind=='count':allowed=['exact eligible open-row displayed count and text']
    elif kind in ('recipient','message_identity'):allowed=['exact admin recipient and existing message identity']
    elif kind=='acknowledge_order':allowed=['exact refusal/render/acknowledgment order and counts']
    else:raise AssertionError(('missing intended mutant mapping',name))
    case='test_open_request_selectors['+marker+']'
    assert any(case in i and any(reason in msg for reason in allowed) for i,msg in zip(failed_ids,messages)),(name,failed_ids,messages)
    if kind in ('omit','late','reason','keyboard_unfiltered'):
     assert any('test_open_request_selectors[later]' in i and any(reason in msg for reason in allowed) for i,msg in zip(failed_ids,messages)),(name,failed_ids,messages)
   evidence['records'].append({'name':name,'disposition':'declared_missing_T053' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_sources_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
