"""Bounded source-only R06/R07 verification; no live services or production edits."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_miniapp_customer_gets.py'
DEPS=['tests/integration/test_composite_telegram_termination.py::test_native_termination','tests/integration/test_composite_miniapp_bank_delete.py::test_native_bank_delete','tests/integration/test_composite_invoice_entry_effects.py::test_native_admin_noapay_entry','tests/integration/test_composite_invoice_entry_effects.py::test_native_signed_nowpayments_ipn']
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
 logs=Path(tempfile.mkdtemp(prefix='batch77-P04-campaign-logs-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch77-R-P04-source-') as directory:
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
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_miniapp_customer_gets::' in x]
   assert len(packet_ids)==25 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    assert proc.returncode==1 and len(failed)==5 and all('authenticated before refusal' in m for m in messages),(name,proc.stdout)
    assert any('test_catalog_entire_active_selection[True]' in x for x in failed_ids) and any('test_overview_configured_zero_balance[composite]' in x for x in failed_ids)
    failures={k:m for k,m in zip(failed_ids,messages)};(HERE/'production-failures.json').write_text(json.dumps(failures,indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==32,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) and 'HTTP500' not in m for m in messages),(name,proc.stdout,proc.stderr)
    # Independently selected assertion targets, never setup/exception-only kills.
    if name.endswith(('_omit','_postupsert','_late_business')):
     entry=name.split('_')[0]
     assert any('test_customer_get[composite-'+entry+']' in x for x in failed_ids),(name,failed_ids)
     assert any('authenticated before refusal' in m for m in messages),(name,messages)
    elif name.endswith('_reason'):assert any('explicit' in m and 'composite refusal' in m for m in messages),(name,messages)
    elif '_strict_' in name:assert any('permitted' in m or 'nonfixed' in m or 'actual authenticated owner customer identity' in m or 'exact single signed authentication' in m for m in messages),(name,messages)
    elif name=='catalog_first_category_only':assert any('test_catalog_entire_active_selection[True]' in x for x in failed_ids) and any('authenticated before refusal' in m for m in messages)
    elif name=='catalog_stock_before_preflight':assert any('test_catalog_entire_active_selection[True]' in x for x in failed_ids) and any('reached business effect' in m for m in messages)
    elif name=='overview_positive_inventory_only':assert any('test_overview_configured_zero_balance[composite]' in x for x in failed_ids) and any('authenticated before refusal' in m for m in messages)
    elif name=='overview_foreign_owner_leak':assert any('foreign selector cannot disclose configured composite status' in m for m in messages)
    elif name.startswith('auth_'):assert any('authentication' in m or 'authenticated owner customer identity' in m for m in messages)
    else:assert any(any(t in m for t in ['exact catalog','exact legacy catalog','exact quote','exact quantity2','exact owned inventory','assert','credit log']) for m in messages),(name,messages)
   evidence['records'].append({'name':name,'disposition':'declared_missing_T053' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_source_sha256':hashlib.sha256(s.encode()).hexdigest(),'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
