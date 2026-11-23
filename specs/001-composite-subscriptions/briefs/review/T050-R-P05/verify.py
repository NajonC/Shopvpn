"""Bounded source-only R08 verification; no live services or production edits."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_miniapp_bank_delete.py'
DEPS=[]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 baseline=(ROOT/SOURCES[0]).read_text();database=(ROOT/SOURCES[1]).read_text();v=list(variants(baseline,database))
 assert len({name for name,*s in v})==len(v)
 for name,s,d in v:
  ast.parse(s);ast.parse(d)
  if name!='reference':assert (s,d)!=v[0][1:]
 if '--preflight' in sys.argv:print('validated transformations',len(v));return
 paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+[PACKET]
 pins={p:sha(ROOT/p) for p in set(paths) if p and Path(p).suffix=='.py' and (ROOT/p).is_file()}
 pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
 logs=Path(tempfile.mkdtemp(prefix='batch78-P05-campaign-logs-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch78-R-P05-source-') as directory:
  owned=Path(directory);scratch=owned/'source';scratch.mkdir();evidence['scratch']=str(owned)
  for rel in set(paths):
   p=Path(rel)
   if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
   dest=scratch/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
  for p in ['miniapp/static','admin_panel/static']:(scratch/p).mkdir(parents=True,exist_ok=True)
  env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1')
  membership=None
  for name,s,d in [('production',baseline,database)]+v:
   (scratch/SOURCES[0]).write_text(s);(scratch/SOURCES[1]).write_text(d);xml=logs/(name+'.xml')
   cmd=[sys.executable,'-m','pytest',PACKET,*(DEPS if name=='reference' else []),'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
   proc=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=150)
   (logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
   tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_miniapp_bank_delete::' in x]
   assert len(packet_ids)==9 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    assert proc.returncode==1 and len(failed)==3 and all('composite bank deletion authenticated before refusal' in m for m in messages),(name,proc.stdout)
    failures={k:m for k,m in zip(failed_ids,messages)};(HERE/'production-failures.json').write_text(json.dumps(failures,indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==9,(name,proc.stdout,proc.stderr)
   elif name.startswith('row_regression_'):
    assert proc.returncode==1 and any('test_native_bank_delete' in x for x in failed_ids) and any('unexpected HTTP500' in m for m in messages),(name,proc.stdout)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) and 'HTTP500' not in m for m in messages),(name,proc.stdout,proc.stderr)
    targets={'omit':('test_bank_delete[config]','authenticated before refusal'),'omit__cfg':('test_bank_delete[config]','authenticated before refusal'),'omit__order':('test_bank_delete[order]','authenticated before refusal'),'omit__product':('test_bank_delete[product]','authenticated before refusal'),'postupsert':('test_bank_delete[config]','authenticated before refusal'),'late_delete':('test_bank_delete[config]','authenticated before refusal'),'reason':('test_bank_delete[config]','explicit bank deletion composite reason'),'strict_legacy':('test_bank_delete[legacy]','signed bank authentication'),'strict_missing':('test_bank_delete[None]','signed bank authentication'),'strict_unrelated':('test_bank_delete[unrelated]','signed bank authentication'),'foreign_disclosure':('test_bank_foreign_selection','foreign bank selection'),'before_signature':('test_bank_invalid_signature','invalid signature cannot disclose'),'wrong_config':('test_bank_delete[None]','exact bank deletion selected config'),'wrong_owner':('test_bank_delete[None]','exact bank deletion selected config'),'duplicate':('test_bank_delete[None]','exact bank deletion selected config'),'payload':('test_bank_delete[None]','permitted bank deletion success'),'keep_config':('test_bank_delete[None]','selected bank config removed'),'keep_visibility':('test_bank_delete[None]','empty associated order hidden'),'delete_sibling':('test_bank_delete[None]','only selected config deletion'),'hide_sibling':('test_bank_delete[None]','visible sibling retained'),'auth_username':('test_bank_delete[None]','signed bank authentication')}
    target,reason=targets[name]
    assert any(target in i and reason in m for i,m in zip(failed_ids,messages)),(name,failed_ids,messages)
   evidence['records'].append({'name':name,'disposition':'declared_missing_T053' if name=='production' else 'passed' if name=='reference' else 'native_reference_regression' if name.startswith('row_regression_') else 'killed','command':cmd,'cwd':str(scratch),'generated_source_sha256':hashlib.sha256(s.encode()).hexdigest(),'generated_database_sha256':hashlib.sha256(d.encode()).hexdigest(),'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
