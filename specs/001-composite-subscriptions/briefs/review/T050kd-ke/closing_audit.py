"""Audit actual generated variants, reviewed runs, source identity and ancestry."""
from pathlib import Path
import hashlib,json,importlib.util
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def campaign(evidence,variant):
 e=json.loads((HERE/evidence).read_text());spec=importlib.util.spec_from_file_location('auditvariants',HERE/variant);v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
 variants=list(v.variants(*((ROOT/p).read_text() for p in v.SOURCES)))
 assert len(variants)==len(e['records'])
 for r,(name,*ss) in zip(e['records'],variants):assert r['name']==name and r['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(v.SOURCES,ss)}
 for p,h in e['hashes'].items():
  path=ROOT/p
  if evidence.startswith('superseded'):
   if p.endswith('test_composite_telegram_toggle_renew_entry.py'):path=HERE/'superseded-test.py.txt'
   elif path.parent==HERE and path.name in ['variants.py','verify.py']:path=HERE/('superseded-'+path.name)
  assert sha(path)==h,str(path)
 assert not Path(e['scratch']).exists()
def main():
 campaign('evidence.json','variants.py')
 if (HERE/'superseded-evidence.json').exists():campaign('superseded-evidence.json','superseded-variants.py')
 for row in json.loads((HERE/'run-inputs.json').read_text()):
  d=Path(row['run_dir']);m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text())
  assert m==row['manifest'] and r==row['result'] and m['source']==r['source_after'] and not r['source_changed']
  assert m['timeout_seconds']==1800 and m['kill_grace_seconds']==15 and m['thread_id']=='mcp:launch:b20c182a0bf42d2d302cef21ac24b36d541f5723c2f13e111674c6bde5bba6e7'
  assert (d/'reviewed.json').exists()
  for p,h in m['source']['files_sha256'].items():assert sha(ROOT/row.get('preserved_files',{}).get(p,p))==h,p
 for name in ['inventory-pins.json','protected.json']:
  for p,h in json.loads((HERE/name).read_text()).items():
   if name=='protected.json' and p=='specs/001-composite-subscriptions/tasks.md':continue
   assert sha(ROOT/p)==h,p
 for name in ['offline-output.json','excluded-offline-output.json']:
  if (HERE/name).exists():assert not Path(json.loads((HERE/name).read_text())['scratch']).exists()
 assert json.loads((HERE/'offline-review.json').read_text())['scratch_deleted']
 print('closing audit PASS: variants, tested identities, reviewed runs, pins, cleanup')
if __name__=='__main__':main()
