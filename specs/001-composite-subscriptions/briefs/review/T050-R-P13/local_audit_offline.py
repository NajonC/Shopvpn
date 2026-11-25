import json,pathlib,hashlib,xml.etree.ElementTree as ET,re,sys
root=pathlib.Path('/home/nojan/projects/shopvpn-develop/Shopvpn');packet,run=sys.argv[1:3];h=root/f'specs/001-composite-subscriptions/briefs/review/T050-R-{packet}';d=pathlib.Path.home()/'.local/state/shopvpn-verification'/run
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text());n=json.loads((d/'notification.json').read_text());assert r['outcome']=='passed' and not r['source_changed'] and r['source_after']==m['source']
f=json.loads((h/'full-inputs.json').read_text());out=pathlib.Path(f['diagnostics']);review=json.loads((h/'offline-review.json').read_text())
assert all(sha(root/p)==v for p,v in f['inputs'].items())
assert all(sha(out/k)==v for k,v in review['diagnostic_hashes'].items())
layout=json.loads((out/'collection.json').read_text());identical=None
if packet=='P11':
 old=json.loads((pathlib.Path(json.loads((h/'excluded-offline-01/full-inputs.json').read_text())['diagnostics'])/'collection.json').read_text());assert layout['ids']==old['ids'] and layout['ids_sha256']==old['ids_sha256'];identical=True
xml=[]
for p in sorted(out.glob('part*.xml')):
 t=ET.parse(p);assert not list(t.iter('error')) and not list(t.iter('skipped'));xml+=list(t.iter('testcase'))
ids=[c.get('classname')+'::'+c.get('name') for c in xml];assert sorted(ids)==layout['ids'] and len(ids)==len(set(ids))==review['cases']
fail={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in xml if c.find('failure') is not None};config=json.loads((h/'full-config.json').read_text());baseline=json.loads((root/config['baseline']).read_text());new=json.loads((h/'expected_failures.json').read_text());assert not baseline.keys()&new.keys() and fail.keys()==baseline.keys()|new.keys()
def stable(s):
 s=re.sub(r'0x[0-9a-fA-F]+','<address>',s.splitlines()[0])
 return re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}','<datetime>',s)
assert all(stable(fail[k])==stable(v) for k,v in {**baseline,**new}.items())
char=[c for c in xml if c.get('classname').startswith('tests.characterization.')]
factory=[c for c in xml if c.get('classname')=='tests.contract.test_provider_factory_legacy']
assert len(char)==588 and len(factory)==53 and all(c.find('failure') is None for c in char+factory)
assert f['scratch_cleaned'] and not pathlib.Path(f['scratch']).exists()
rec={'run_id':run,'run_dir':str(d),'manifest':m,'result':r,'notification_status':n['status'],'disposition':'accepted complete offline','independently_verified_exact_collection_xml':True,'identical_full_membership_to_excluded_timeout':identical,'source_input_pins_verified':True,'diagnostic_hashes_verified':True,'counts':{k:review[k] for k in ['cases','passes','declared_failures','inherited_failures','new_failures','changed_declared_failures','characterization_passes','provider_factory_passes','errors','skips']},'logpath':str(d/'check.log'),'log_sha256':sha(d/'check.log')}
(h/'full-run-review.json').write_text(json.dumps(rec,indent=2)+'\n')
(h/'failure-reconciliation.json').write_text(json.dumps({'baseline':config['baseline'],'inherited_ids':sorted(baseline),'new':new,'changed':{},'unexpected':[],'lost':[],'canonical_reason_changes':{},'implementing_task':'T053','normalization':'first line, hex object addresses and rendered timestamps only, same recorded canonical protocol'},indent=2)+'\n')
print(json.dumps(rec['counts']));print('exact collection and XML membership verified; scratch cleaned; no canonical reason differences')
