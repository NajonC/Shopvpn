"""Finite production/reference/mutant campaign, exact case/reason acceptance."""
from pathlib import Path
import ast,hashlib,importlib.util,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES,EXPECT
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_selected_admin_provider_status.py';COUNT=45
DEPS=['tests/integration/test_composite_admin_abangateway_status_guards.py','tests/integration/test_composite_admin_blupal_status_guards.py','tests/integration/test_composite_admin_aban_catalog_status_guards.py','tests/integration/test_composite_admin_blupal_catalog_status_guards.py','tests/integration/test_composite_invoice_entry_effects.py::test_admin_noapay_entry','tests/integration/test_composite_invoice_entry_effects.py::test_native_admin_noapay_entry']
NEGATIVES=('custom_target','custom_product','pool_target','request_target','request_product','pool_product','custom_purchase')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 spec=importlib.util.spec_from_file_location('runtime_identity',ROOT/'specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m.observe()
def main():
 baseline=[(ROOT/p).read_text() for p in SOURCES];v=list(variants(*baseline));assert len({n for n,*_ in v})==len(v) and len({tuple(t) for _,*t in v})==len(v)
 for name,*texts in v:
  assert texts!=baseline
  for s in texts:ast.parse(s)
 paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+[PACKET]
 pins={p:sha(ROOT/p) for p in set(paths) if p and Path(p).suffix=='.py' and (ROOT/p).is_file()};pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')});pins.update({p:sha(ROOT/p) for p in ['requirements.txt','requirements-dev.txt']})
 logs=Path(tempfile.mkdtemp(prefix='batch93-P36-campaign-',dir=Path.home()/'.local/state'));begin=identity();(HERE/'campaign-runtime-begin.json').write_text(json.dumps(begin,indent=2)+'\n');assert begin['identity']==json.loads(Path('/home/nojan/.local/state/shopvpn-batch93-20261203/runtime-baseline.json').read_text())['identity']
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True),'logs':str(logs),'records':[],'runtime_identity_begin':begin['identity_sha256']}
 try:
  with tempfile.TemporaryDirectory(prefix='batch93-P36-source-') as directory:
   owned=Path(directory);scratch=owned/'source';scratch.mkdir();evidence['scratch']=str(owned)
   for rel in set(paths):
    p=Path(rel)
    if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
    dest=scratch/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
   for p in ['miniapp/static','admin_panel/static']:(scratch/p).mkdir(parents=True,exist_ok=True)
   env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1');membership=None
   for name,*texts in [('production',*baseline)]+v:
    for p,s in zip(SOURCES,texts):(scratch/p).write_text(s)
    generated=logs/name;generated.mkdir()
    for p,s in zip(SOURCES,texts):(generated/Path(p).name).write_text(s)
    xml=logs/(name+'.xml');targets=[PACKET] if name in ('production','reference') else [PACKET+'::test_selected_admin_provider_status['+e+'-'+mode+']' for e,mode,_ in EXPECT[name]]
    cmd=[sys.executable,'-m','pytest',*targets,*(DEPS if name=='reference' else []),'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
    proc=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=180);(logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
    tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None];ids=[c.get('classname')+'::'+c.get('name') for c in cases]
    assert len(ids)==len(set(ids)) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
    packet_ids=[i for i in ids if 'test_composite_selected_admin_provider_status::' in i]
    if name in ('production','reference'):
     assert len(packet_ids)==COUNT and len(cases)==(COUNT+sum(1 for i in ids if 'test_composite_selected_admin_provider_status::' not in i) if name=='reference' else COUNT),(name,ids)
     if membership is None:membership=packet_ids
     assert packet_ids==membership
    else:assert set(ids)=={i for i in membership if any(i.endswith('['+e+'-'+mode+']') for e,mode,_ in EXPECT[name])},(name,ids)
    failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
    if name=='production':
     expected={x for x in ids if any(x.endswith('-'+mode+']') for mode in NEGATIVES)}
     assert proc.returncode==1 and set(failed_ids)==expected,(name,proc.stdout,proc.stderr)
     assert all('selected admin provider admission before progress verifier status and fulfillment' in m for m in messages),(name,messages)
     (HERE/'production-failures.json').write_text(json.dumps(dict(zip(failed_ids,messages)),indent=2)+'\n')
    elif name=='reference':assert proc.returncode==0 and not failed,(name,proc.stdout,proc.stderr)
    else:
     assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) and 'assert 500' not in m for m in messages),(name,proc.stdout,proc.stderr)
     for binding,mode,reason in EXPECT[name]:
      assert any(f'test_selected_admin_provider_status[{binding}-{mode}]' in i and reason in msg for i,msg in zip(failed_ids,messages)),(name,failed_ids,messages)
    evidence['records'].append({'name':name,'disposition':'declared_missing_T052' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_sources_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
    (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
   assert all(sha(ROOT/p)==h for p,h in pins.items())
  evidence['scratch_cleaned']=not owned.exists()
 finally:
  end=identity();(HERE/'campaign-runtime-end.json').write_text(json.dumps(end,indent=2)+'\n');evidence.update(runtime_identity_end=end['identity_sha256'],runtime_stable=begin['identity']==end['identity']);(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');assert evidence['runtime_stable']
if __name__=='__main__':main()
