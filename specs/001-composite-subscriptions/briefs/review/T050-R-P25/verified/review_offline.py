from pathlib import Path
import json,hashlib,sys,xml.etree.ElementTree as ET,re
r=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');packet,run=sys.argv[1:];h=r/f'specs/001-composite-subscriptions/briefs/review/T050-R-{packet}/verified';d=Path.home()/'.local/state/shopvpn-verification'/run
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
m=json.loads((d/'manifest.json').read_text());result=json.loads((d/'result.json').read_text());assert result['outcome']=='passed' and result['source_changed'] is False and m['source']==result['source_after']
assert m['thread_id']=='mcp:launch:925df0fd5c959de18b95370a6002dd6b8e8c1b1874401d5652e2d039069744f7'
for p,s in m['source']['files_sha256'].items():assert sha(Path(p))==s,(p,'manifest input changed')
a=json.loads((h/'full-inputs.json').read_text());assert a['scratch_cleaned'] and not Path(a['scratch']).exists()
for p,s in a['inputs'].items():assert sha(r/p)==s,(p,'full input changed')
assert sha(Path(a['interpreter']).resolve())==a['interpreter_sha256']
o=Path(a['diagnostics']);review=json.loads((o/'offline-review.json').read_text());collection=json.loads((o/'collection.json').read_text())
for p,s in review['diagnostic_hashes'].items():assert sha(o/p)==s
cases=[]
for i in range(8):
 t=ET.parse(o/f'part{i}.xml');assert not list(t.iter('error')) and not list(t.iter('skipped'));cases+=list(t.iter('testcase'))
ids=[c.get('classname')+'::'+c.get('name') for c in cases];assert len(ids)==len(set(ids)) and sorted(ids)==collection['ids']
assert hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest()==review['ids_sha256']
fail={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None}
assert fail==json.loads((h/'offline-failures.json').read_text())
config=json.loads((h/'full-config.json').read_text());old=json.loads((r/config['baseline']).read_text());new=json.loads((h/'expected_failures.json').read_text());assert not set(old)&set(new) and set(fail)==set(old)|set(new)
def stable(s):
 s=re.sub(r'0x[0-9a-fA-F]+','<address>',s.splitlines()[0]);return re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}','<datetime>',s)
assert all(stable(fail[k])==stable(v) for k,v in {**old,**new}.items())
char=[c for c in cases if c.get('classname').startswith('tests.characterization.')];factory=[c for c in cases if c.get('classname')=='tests.contract.test_provider_factory_legacy'];assert len(char)==588 and len(factory)==53 and all(c.find('failure') is None for c in char+factory)
out={'run_id':run,'independently_verified_collection_xml_inputs':True,'source_changed':False,'scratch_cleaned':True,'result':review,'manifest_sha256':sha(d/'manifest.json'),'runner_result_sha256':sha(d/'result.json'),'runner_log_sha256':sha(d/'check.log'),'baseline_sha256':sha(r/config['baseline']),'new_failures':new,'inherited_count':len(old),'unexpected':[],'lost':[],'changed_canonical_reasons':{},'input_interpreter_dependencies_verified':True}
(h/'full-run-review.json').write_text(json.dumps(out,indent=2)+'\n');print({k:review[k] for k in ['cases','passes','declared_failures','inherited_failures','new_failures','ids_sha256']})
