"""Bounded source-only R09 verification; no live services or production edits."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_replacement_inventory.py'
DEPS=['tests/integration/test_composite_admin_initial_supply.py::test_patch_supply_before_profile_credit_audit']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 baseline=(ROOT/SOURCES[0]).read_text();v=list(variants(baseline))
 assert len({name for name,*s in v})==len(v)
 for name,s in v:
  ast.parse(s)
  if name!='reference':assert s!=v[0][1]
 if '--preflight' in sys.argv:print('validated transformations',len(v));return
 paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+[PACKET]
 pins={p:sha(ROOT/p) for p in set(paths) if p and Path(p).suffix=='.py' and (ROOT/p).is_file()}
 pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
 logs=Path(tempfile.mkdtemp(prefix='batch78-P06-campaign-logs-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch78-R-P06-source-') as directory:
  owned=Path(directory);scratch=owned/'source';scratch.mkdir();evidence['scratch']=str(owned)
  for rel in set(paths):
   p=Path(rel)
   if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
   dest=scratch/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
  for p in ['miniapp/static','admin_panel/static']:(scratch/p).mkdir(parents=True,exist_ok=True)
  env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1')
  membership=None
  for name,s in [('production',baseline)]+v:
   (scratch/SOURCES[0]).write_text(s);xml=logs/(name+'.xml')
   cmd=[sys.executable,'-m','pytest',PACKET,*(DEPS if name=='reference' else []),'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
   proc=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=150)
   (logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
   tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_replacement_inventory::' in x]
   assert len(packet_ids)==4 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    assert proc.returncode==1 and len(failed)==1 and 'test_omitted_owned_inventory[composite]' in failed_ids[0] and 'omitted composite replacement reached profile/status/model write' in messages[0],(name,proc.stdout)
    failures=dict(zip(failed_ids,messages));(HERE/'production-failures.json').write_text(json.dumps(failures,indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==12,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) and 'HTTP500' not in m for m in messages),(name,proc.stdout,proc.stderr)
    if name in ['omit','submitted_only','late_profile']:target,reason='composite','omitted composite replacement reached profile/status/model write'
    elif name=='reason':target,reason='composite','explicit omitted composite replacement refusal'
    elif name.startswith('strict_'):target,reason={'strict_legacy':'legacy','strict_missing':'None','strict_other_owner':'other_owner'}[name],'ordinary omitted replacement permitted'
    elif name in ['sign','wrong_owner','wrong_product','wrong_amount','wrong_admin','wrong_log','omit_adjust','submitted_iteration']:target,reason='None','exact omitted replacement owner/product/negative delta/admin/reason set'
    elif name=='wrong_profile':target,reason='None','replacement profile selected owner'
    elif name=='wrong_status':target,reason='None','replacement selected status'
    elif name=='wrong_panel':target,reason='None','replacement selected panel'
    elif name=='wrong_model':target,reason='None','replacement selected model and submitted product'
    elif name in ['wrong_audit_actor','wrong_audit_owner']:target,reason='None','exact replacement final audit actor and owner'
    elif name=='payload':target,reason='None','ordinary omitted replacement permitted'
    elif name=='audit_before_adjust':target,reason='None','replacement audit after last negative adjustment and log'
    else:raise AssertionError(name)
    assert any('test_omitted_owned_inventory['+target+']' in i and reason in m for i,m in zip(failed_ids,messages)),(name,failed_ids,messages)
   evidence['records'].append({'name':name,'disposition':'declared_missing_T052' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_source_sha256':hashlib.sha256(s.encode()).hexdigest(),'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
