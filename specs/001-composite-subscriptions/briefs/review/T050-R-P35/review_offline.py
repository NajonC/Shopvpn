from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as ET,importlib.util,sys
root=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');packet,run,prior=sys.argv[1:];h=root/'specs/001-composite-subscriptions/briefs/review'/('T050-R-'+packet);old=h.parent/('T050-R-'+prior);r=Path('/home/nojan/.local/state/shopvpn-verification')/run
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();read=lambda p:json.loads(p.read_text());manifest=read(r/'manifest.json');result=read(r/'result.json');assert result['outcome']=='passed' and not result['source_changed'];assert manifest['thread_id']=='mcp:launch:9b3c40927a94a9f3cb9563bdf6e3168515d0a0eb2cf83ea24d521fa7ba00e83d'
inputs=read(h/'full-inputs.json');assert all(sha(root/p)==v for p,v in inputs['inputs'].items());assert inputs['scratch_cleaned'] and not Path(inputs['scratch']).exists();output=Path(inputs['diagnostics']);review=read(h/'offline-review.json');layout=read(output/'collection.json');oldlayout=read(Path(read(old/'full-inputs.json')['diagnostics'])/'collection.json');campaign=read(h/'campaign-review.json');evidence=read(h/'evidence.json');new=evidence['records'][0]['collected_ids'];assert set(layout['ids'])==set(oldlayout['ids'])|set(new) and not set(oldlayout['ids'])&set(new);assert layout['ids_sha256']==hashlib.sha256('\n'.join(sorted(layout['ids'])).encode()).hexdigest();assert len(layout['partitions'])==8
allids=[];partition_records=[]
def canonical(node):
 parts=node.split('::');key=parts[0][:-3].replace('/','.')
 if len(parts)>2:key+='.'+'.'.join(parts[1:-1])
 return key+'::'+parts[-1]
for i,selectors in enumerate(layout['partitions']):
 xml=output/f'part{i}.xml';tree=ET.parse(xml);cases=list(tree.iter('testcase'));ids=[c.get('classname')+'::'+c.get('name') for c in cases];expected=[]
 for selector in selectors:
  if '::' in selector:expected.append(canonical(selector))
  else:
   base=selector[:-3].replace('/','.');expected += [x for x in layout['ids'] if x.startswith(base+'::') or x.startswith(base+'.')]
 assert len(ids)==len(set(ids)) and set(ids)==set(expected) and len(ids)==layout['partition_counts'][i];assert not set(allids)&set(ids);allids+=ids;assert not list(tree.iter('error')) and not list(tree.iter('skipped'));assert (output/f'part{i}.args').read_text()=='\n'.join(selectors)+'\n'
 partition_records.append({'partition':i,'selectors':selectors,'actual_ids_sha256':hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest(),'case_count':len(ids),'xml_sha256':sha(xml)})
assert sorted(allids)==layout['ids'];fail=read(h/'offline-failures.json');oldfail=read(old/'offline-failures.json');newfail=read(h/'expected_failures.json');assert not set(oldfail)&set(newfail) and set(fail)==set(oldfail)|set(newfail)
def stable(s):
 s=re.sub(r'0x[0-9a-fA-F]+','<address>',s.splitlines()[0]);return re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}','<datetime>',s)
assert all(stable(v)==stable(fail[k]) for k,v in {**oldfail,**newfail}.items());assert review['characterization_passes']==588 and review['provider_factory_passes']==53 and review['errors']==review['skips']==0
for name,digest in review['diagnostic_hashes'].items():assert sha(output/name)==digest
processes=read(output/'part-processes.json');assert len(processes)==8 and all('1048576              1048576' in p['limits'] for p in processes)
spec=importlib.util.spec_from_file_location('runtime',root/'specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);runtime=m.observe();assert runtime['identity']==read(Path('/home/nojan/.local/state/shopvpn-batch93-20261203/runtime-baseline.json'))['identity'];assert inputs['runtime_stable'] and inputs['runtime_identity_begin']==inputs['runtime_identity_end']==runtime['identity_sha256'];(h/'full-runtime-review.json').write_text(json.dumps(runtime,indent=2)+'\n')
record={'run_id':run,'run_dir':str(r),'exact_old_union_new_collection':True,'baseline_ids':len(oldlayout['ids']),'new_ids':new,'collection_ids_sha256':layout['ids_sha256'],'all8_disjoint_exact_XML_selector_partitions':partition_records,'cases':len(layout['ids']),'passes':review['passes'],'failures':len(fail),'inherited_failures':len(oldfail),'new_failures':len(newfail),'lost_unexpected_or_reason_changes':0,'characterization_passes':588,'factory_passes':53,'all_actual_pytest_original_soft_hard_NOFILE':[1048576,1048576],'runtime_identity':runtime['identity_sha256'],'source_unchanged':True,'scratch_cleaned':True,'raw_hashes':{p.name:sha(p) for p in r.iterdir() if p.is_file()}}
(h/'full-run-review.json').write_text(json.dumps(record,indent=2)+'\n');print({k:v for k,v in record.items() if k in ('cases','passes','failures','inherited_failures','new_failures','collection_ids_sha256','runtime_identity')})
