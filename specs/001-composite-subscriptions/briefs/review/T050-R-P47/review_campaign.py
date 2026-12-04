"""Independent raw XML/log/generated source reconciliation; no behavior execution."""
from pathlib import Path
import hashlib,importlib.util,json,sys,xml.etree.ElementTree as ET
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(sys.argv[1]).resolve();RUN=Path(sys.argv[2]);TEST=sys.argv[3]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
 manifest=read(RUN/'manifest.json');result=read(RUN/'result.json');e=read(HERE/'evidence.json')
 assert not (RUN/'reviewed.json').exists();assert result['outcome']=='passed' and result['source_changed'] is False and manifest['source']==result['source_after']
 assert manifest['thread_id']=='mcp:launch:a057311dc99ebee7757c71ad3d4566197e0c7e636fe5ee15148a09ca3cfedbb2' and manifest['timeout_seconds']==1800 and manifest['kill_grace_seconds']==15
 for p,h in manifest['source']['files_sha256'].items():assert sha(ROOT/p)==h,p
 for p,h in e['inputs'].items():assert sha(ROOT/p)==h,p
 s=importlib.util.spec_from_file_location('variants_review',HERE/'variants.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);variants=list(m.variants(*[(ROOT/p).read_text() for p in m.SOURCES]));expected={n:t for n,*t in [('production',*[(ROOT/p).read_text() for p in m.SOURCES])]+variants}
 assert [r['name'] for r in e['records']]==list(expected)
 logs=Path(e['logs']);reviewed=[]
 for r in e['records']:
  n=r['name'];xml=logs/(n+'.xml');tree=ET.parse(xml);cases=list(tree.iter('testcase'));ids=[c.get('classname')+'::'+c.get('name') for c in cases];fails={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None}
  assert ids==r['collected_ids'] and list(fails)==r['failed_ids'] and list(fails.values())==r['failure_messages']
  assert not list(tree.iter('error')) and not list(tree.iter('skipped'));assert len(ids)==len(set(ids))
  assert sha(Path(r['logpath']))==r['log_sha256'];assert r['test_sha256']==sha(ROOT/TEST)
  assert '--network=deny' in r['command'] and any(x.startswith('--basetemp='+e['scratch']+'/') for x in r['command'])
  for path,txt in zip(m.SOURCES,expected[n]):
   assert sha(logs/n/Path(path).name)==hashlib.sha256(txt.encode()).hexdigest()==r['generated_sources_sha256'][path]
  if n not in ('production','reference'):
   wanted=m.EXPECT[n];assert set(ids)=={i for i in prod['collected_ids'] if any(i.endswith('['+p+'-'+mode+']') for p,mode,_ in wanted)}
   assert fails and all(msg.startswith(('AssertionError:','assert ')) and 'assert 500' not in msg for msg in fails.values())
   for path,mode,reason in wanted:assert any(i.endswith('['+path+'-'+mode+']') and reason in msg for i,msg in fails.items()),(n,path,mode,reason,fails)
  reviewed.append({'name':n,'ids':ids,'failed_ids_reasons':fails,'xml':str(xml),'xml_sha256':sha(xml),'log_sha256':r['log_sha256'],'generated_sources_sha256':r['generated_sources_sha256'],'disposition':r['disposition']})
  if n=='production':prod=r
  if n=='reference':ref=r
 assert set(prod['collected_ids'])<=set(ref['collected_ids']) and not ref['failed_ids']
 assert not Path(e['scratch']).exists() and e['runtime_stable'];spec=importlib.util.spec_from_file_location('runtime',ROOT/'specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py');rt=importlib.util.module_from_spec(spec);spec.loader.exec_module(rt);runtime=rt.observe();assert runtime['identity_sha256']==e['runtime_identity_begin']==e['runtime_identity_end'];(HERE/'campaign-runtime-review.json').write_text(json.dumps(runtime,indent=2)+'\n')
 missing=dict(zip(prod['failed_ids'],prod['failure_messages']));report={'run_id':manifest['run_id'],'run_dir':str(RUN),'records_reviewed':len(reviewed),'new_cases':len(prod['collected_ids']),'production_pass_ids':sorted(set(prod['collected_ids'])-set(missing)),'production_passes':len(prod['collected_ids'])-len(missing),'missing_ids_reasons':missing,'canonical_missing_reason_by_id':{k:v.splitlines()[0] for k,v in missing.items()},'reference_executions':len(ref['collected_ids']),'reference_new':len(prod['collected_ids']),'reference_dependencies':sorted(set(ref['collected_ids'])-set(prod['collected_ids'])),'dependency_new_primary_credit':0,'valid_required_mutation_kills':len(reviewed)-2,'records':reviewed,'source_stable':True,'runtime_identity':runtime['identity_sha256'],'scratch_cleaned':True,'entire_excluded_campaign_credit':0}
 (HERE/'campaign-review.json').write_text(json.dumps(report,indent=2)+'\n');(HERE/'expected_failures.json').write_text(json.dumps(missing,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k in ['new_cases','production_passes','reference_executions','valid_required_mutation_kills','runtime_identity']}))
if __name__=='__main__':main()
