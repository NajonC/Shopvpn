"""R11/R12 source-only campaign with intended ID/assertion acceptance per mutation."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
PACKET='tests/integration/test_composite_stored_request_discriminators.py'
DEPS=['tests/integration/test_composite_no_bot_fulfillment.py']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 baseline=[(ROOT/p).read_text() for p in SOURCES];v=list(variants(*baseline))
 assert len(v)==40 and len({t[0] for t in v})==len(v)
 for name,*texts in v:
  for s in texts:ast.parse(s)
 paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+[PACKET]
 pins={p:sha(ROOT/p) for p in set(paths) if p and Path(p).suffix=='.py' and (ROOT/p).is_file()}
 pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
 logs=Path(tempfile.mkdtemp(prefix='batch79-P08-campaign-',dir=Path.home()/'.local/state'))
 evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True),'logs':str(logs),'records':[]}
 with tempfile.TemporaryDirectory(prefix='batch79-P08-source-') as directory:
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
   ids=[c.get('classname')+'::'+c.get('name') for c in cases];packet_ids=[x for x in ids if 'test_composite_stored_request_discriminators::' in x]
   assert len(packet_ids)==9 and len(set(ids))==len(ids) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
   if membership is None:membership=packet_ids
   assert packet_ids==membership
   failed_ids=[c.get('classname')+'::'+c.get('name') for c in failed];messages=[c.find('failure').get('message','') for c in failed]
   if name=='production':
    assert proc.returncode==1 and len(failed)==3 and all(any('['+x+']' in i for x in ['web-request','telegram-request','telegram-later']) and 'composite stored discriminator reached registration/settings/credit/completion' in m for i,m in zip(failed_ids,messages)),(name,proc.stdout)
    (HERE/'production-failures.json').write_text(json.dumps(dict(zip(failed_ids,messages)),indent=2)+'\n')
   elif name=='reference':assert proc.returncode==0 and not failed and len(cases)==25,(name,proc.stdout,proc.stderr)
   else:
    assert proc.returncode==1 and failed and all(m.startswith(('AssertionError:','assert ')) for m in messages),(name,proc.stdout,proc.stderr)
    entry='web' if name.startswith(('web_','C05_')) else 'telegram'
    kind=name.split('_',1)[1];marker='legacy'
    reasons={'wrong_panel':'exact stored selected owner panel','wrong_completion_owner':'exact stored completion request and owner','wrong_registration_flag':'exact stored registration owner arguments','wrong_interface_setting':'exact stored interface setting','wrong_owner':'exact stored primary grant owner product quantity reviewer reason','wrong_quantity':'exact stored primary grant owner product quantity reviewer reason','wrong_admin':'exact stored primary grant owner product quantity reviewer reason','wrong_reason':'exact stored primary grant owner product quantity reviewer reason','wrong_product':'exact stored primary grant owner product quantity reviewer reason','complete_before_credit':'stored credit and log persist before completion','wrong_recipient':'exact stored requester and admin recipients','notice_before_complete':'stored completion precedes requester and admin publication','owner_requester_swap':'exact stored registration owner arguments','strict_request':'ordinary stored discriminator permitted'}
    if kind in ['omit','request_omit','late_registration']:
     marker='request';reason='composite stored discriminator reached registration/settings/credit/completion'
    elif kind=='later_omit':marker='later';reason='composite stored discriminator reached registration/settings/credit/completion'
    elif kind=='reason_request':marker='request';reason='explicit web stored request composite refusal' if entry=='web' else 'explicit Telegram stored discriminator refusal to selected requester'
    elif kind=='reason_later':marker='later';reason='explicit Telegram stored discriminator refusal to selected requester'
    elif name=='shared_fixed_credit_log_omitted':entry='web';reason='stored credit and log persist before completion'
    else:reason=reasons[kind]
    assert any('test_stored_discriminators['+entry+'-'+marker+']' in i and reason in m for i,m in zip(failed_ids,messages)),(name,failed_ids,messages)
   evidence['records'].append({'name':name,'disposition':'declared_missing_T052' if name=='production' else 'passed' if name=='reference' else 'killed','command':cmd,'cwd':str(scratch),'generated_sources_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'test_sha256':sha(scratch/PACKET),'collected_ids':ids,'failed_ids':failed_ids,'failure_messages':messages,'logpath':str(logs/(name+'.log')),'log_sha256':sha(logs/(name+'.log'))})
   (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
  assert all(sha(ROOT/p)==v for p,v in pins.items())
 evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
