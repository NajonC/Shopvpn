"""Source-only local R10 reference/mutation campaign. All failures checked by ID/reason."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_selected_request_sql.py'
DEPS=['tests/integration/test_composite_reseller_direct_manual.py','tests/integration/test_composite_reseller_direct_gateway.py']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 baseline=(ROOT/SOURCES[0]).read_text();v=list(variants(baseline))
 for name,s in v:ast.parse(s)
 if '--preflight' in sys.argv:print('validated',len(v));return
 paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+[PACKET]
 pins={p:sha(ROOT/p) for p in set(paths) if p and Path(p).suffix=='.py' and (ROOT/p).is_file()}
 pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
 logs=Path(tempfile.mkdtemp(prefix='batch79-P07-campaign-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch79-P07-source-') as directory:
  owned=Path(directory);scratch=owned/'source';scratch.mkdir();evidence['scratch']=str(owned)
  for rel in set(paths):
   p=Path(rel)
   if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
   dest=scratch/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
  for p in ['miniapp/static','admin_panel/static']:(scratch/p).mkdir(parents=True,exist_ok=True)
  env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1');membership=None
  for name,s in [('production',baseline)]+v:
   (scratch/SOURCES[0]).write_text(s);xml=logs/(name+'.xml')
   cmd=[sys.executable,'-m','pytest',PACKET,*(DEPS if name=='reference' else []),'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
   proc=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=240)
   (logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
   tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_selected_request_sql::' in x]
   assert len(packet_ids)==8 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    assert proc.returncode==1 and len(failed)==2 and all('test_selected_request_sql[composite-' in i and 'composite later selected SQL reached status transition/tier switch' in m for i,m in zip(failed_ids,messages)),(name,proc.stdout)
    (HERE/'production-failures.json').write_text(json.dumps(dict(zip(failed_ids,messages)),indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) for m in messages),(name,proc.stdout,proc.stderr)
    entry=name.split('_')[0];kind=name[len(entry)+1:]
    target='composite' if kind in ['omit','primary_only','late','reason'] else 'legacy'
    reason={'omit':'composite later selected SQL reached status transition/tier switch','primary_only':'composite later selected SQL reached status transition/tier switch','late':'composite later selected SQL reached status transition/tier switch','reason':'explicit selected SQL composite refusal','strict':'ordinary selected SQL permitted','owner':'exact selected SQL tier switch arguments','tier':'exact selected SQL tier switch arguments','status':'exact selected SQL status owner tier reviewer','reviewer':'exact selected SQL status owner tier reviewer','early_switch':'selected SQL committed before tier switch','repeat':'selected SQL second invocation has no effects'}[kind]
    assert any('test_selected_request_sql['+target+'-'+entry+']' in i and reason in m for i,m in zip(failed_ids,messages)),(name,failed_ids,messages)
   evidence['records'].append({'name':name,'disposition':'declared_missing_T052' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_source_sha256':hashlib.sha256(s.encode()).hexdigest(),'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
