"""Independent complete collection/selector/argument/XML/reason identity review."""
from pathlib import Path
import hashlib,importlib.util,json,re,sys,xml.etree.ElementTree as ET
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(sys.argv[1]).resolve();RUN=Path(sys.argv[2]);PRIOR=Path(sys.argv[3]).resolve()
read=lambda p:json.loads(p.read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def stable(s):
 s=re.sub(r'0x[0-9a-fA-F]+','<address>',s.splitlines()[0]);return re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}','<datetime>',s)
def select(sel,ids):
 a=sel.split('::');module=a[0][:-3].replace('/','.');prefix=module+('::' if len(a)==1 else ('.'+'.'.join(a[1:-1]) if len(a)>2 else '')+'::'+a[-1]);return {i for i in ids if i.startswith(prefix)} if len(a)==1 else {prefix}&set(ids)
def main():
 manifest=read(RUN/'manifest.json');result=read(RUN/'result.json');inputs=read(HERE/'full-inputs.json');out=Path(inputs['diagnostics']);layout=read(out/'collection.json');report=read(HERE/'offline-review.json');campaign=read(HERE/'campaign-review.json');prior=read(Path(read(PRIOR/'full-inputs.json')['diagnostics'])/'collection.json')
 assert not (RUN/'reviewed.json').exists();assert result['outcome']=='passed' and result['source_changed'] is False and manifest['source']==result['source_after'];assert manifest['timeout_seconds']==1800 and manifest['kill_grace_seconds']==15 and manifest['thread_id']=='mcp:launch:a057311dc99ebee7757c71ad3d4566197e0c7e636fe5ee15148a09ca3cfedbb2'
 for p,h in manifest['source']['files_sha256'].items():assert sha(ROOT/p)==h,p
 for p,h in inputs['inputs'].items():assert sha(ROOT/p)==h,p
 for n,h in report['diagnostic_hashes'].items():assert sha(out/n)==h,n
 ids=layout['ids'];new=campaign['records'][0]['ids'];assert len(ids)==len(set(ids)) and not set(prior['ids'])&set(new) and set(ids)==set(prior['ids'])|set(new);assert hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest()==layout['ids_sha256']==report['ids_sha256']
 oldfail=read(PRIOR/'offline-failures.json');newfail=read(HERE/'expected_failures.json');assert not set(oldfail)&set(newfail);want={**oldfail,**newfail};fail={};union=set();parts=[];char=[];factory=[]
 for j,selectors in enumerate(layout['partitions']):
  assert (out/f'part{j}.args').read_text().splitlines()==selectors
  intended=set()
  for sel in selectors:
   subset=select(sel,ids);assert subset and not subset&intended,(j,sel);intended|=subset
  tree=ET.parse(out/f'part{j}.xml');cases=list(tree.iter('testcase'));got=[c.get('classname')+'::'+c.get('name') for c in cases];assert len(got)==len(set(got)) and set(got)==intended and not set(got)&union;union|=set(got)
  assert len(got)==layout['partition_counts'][j] and not list(tree.iter('error')) and not list(tree.iter('skipped'))
  for c,i in zip(cases,got):
   if c.find('failure') is not None:fail[i]=c.find('failure').get('message','')
   if c.get('classname').startswith('tests.characterization.'):char.append(i)
   if c.get('classname')=='tests.contract.test_provider_factory_legacy':factory.append(i)
  cmd=report['commands'][j];assert cmd[3]=='@'+str(out/f'part{j}.args') and '--network=deny' in cmd and f'--basetemp={inputs["scratch"]}/pytest-state-{j}' in cmd
  parts.append({'partition':j,'selectors':selectors,'ids':sorted(got),'args_sha256':sha(out/f'part{j}.args'),'xml_sha256':sha(out/f'part{j}.xml'),'log_sha256':sha(out/f'part{j}.log')})
 assert union==set(ids) and set(fail)==set(want) and all(stable(fail[k])==stable(want[k]) for k in fail);assert fail==read(HERE/'offline-failures.json')
 assert len(char)==588 and len(factory)==53 and not set(char+factory)&set(fail)
 procs=read(out/'part-processes.json');assert len(procs)==8 and all('1048576              1048576' in x['limits'] and 't3code-codex-' not in x['cgroup'] and ('shopvpn-batch99-'+HERE.name[-3:].lower()+'-full.service') in x['cgroup'] for x in procs)
 assert not Path(inputs['scratch']).exists() and inputs['runtime_stable'];s=importlib.util.spec_from_file_location('runtime',ROOT/'specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);runtime=m.observe();assert runtime['identity_sha256']==inputs['runtime_identity_begin']==inputs['runtime_identity_end'];(HERE/'full-runtime-review.json').write_text(json.dumps(runtime,indent=2)+'\n')
 reviewed={'run_id':manifest['run_id'],'run_dir':str(RUN),'exact_prior_collection_union_new':True,'prior_ids_sha256':prior['ids_sha256'],'new_ids':new,'cases':len(ids),'passes':len(ids)-len(fail),'declared_failures':len(fail),'inherited_failures':len(oldfail),'new_failures':len(newfail),'collection_sha256':layout['ids_sha256'],'partitions':parts,'exact_failure_id_reason_reconciliation':True,'canonical_failure_reasons':{k:stable(v) for k,v in fail.items()},'characterization_passes':len(char),'provider_factory_passes':len(factory),'source_test_tool_input_identity_stable':True,'runtime_identity':runtime['identity_sha256'],'actual_partition_nofile':procs,'scratch_cleaned':True}
 (HERE/'full-run-review.json').write_text(json.dumps(reviewed,indent=2)+'\n');print(json.dumps({k:v for k,v in reviewed.items() if k in ['cases','passes','declared_failures','inherited_failures','new_failures','collection_sha256','runtime_identity']}))
if __name__=='__main__':main()
