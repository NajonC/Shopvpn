"""Reconstruct reviewed source, mutant/run identities, protected files and pins."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE))
from variants import variants,SOURCES
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 e=json.loads((HERE/'evidence.json').read_text());vs=list(variants(*( (ROOT/f).read_text() for f in SOURCES)))
 assert len(vs)==len(e['records'])
 for f,h in e['hashes'].items():assert sha(ROOT/f)==h,f
 for r,(n,*ss) in zip(e['records'],vs):
  assert r['name']==n and r['source_sha256']=={f:hashlib.sha256(s.encode()).hexdigest() for f,s in zip(SOURCES,ss)}
 assert not Path(e['scratch']).exists()
 for r in json.loads((HERE/'run-inputs.json').read_text()):
  run=Path(r['run_dir']);m=json.loads((run/'manifest.json').read_text());v=json.loads((run/'result.json').read_text())
  assert m==r['manifest'] and v==r['result'] and not v['source_changed']
  assert m['source']==v['source_after']
  assert v['outcome']==('failed' if r['disposition'].startswith('EXCLUDED') else 'passed')
  assert m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
  assert m['thread_id']=='mcp:launch:c1e741c99ae628fe4d3a27dd80e1f1a6575c9e4a49661502a402efc5f8debaf1'
  assert (run/'reviewed.json').exists()
  for f,h in m['source']['files_sha256'].items():assert sha(ROOT/r.get('preserved_files',{}).get(f,f))==h,f
 for filename in ['inventory-pins.json','protected.json']:
  for f,h in json.loads((HERE/filename).read_text()).items():
   if filename=='protected.json' and f=='specs/001-composite-subscriptions/tasks.md':continue
   assert sha(ROOT/f)==h,f
 assert json.loads((HERE/'offline-review.json').read_text())['scratch_deleted']
 assert not Path(json.loads((HERE/'offline-output.json').read_text())['scratch']).exists()
 print('closing audit PASS: reviewed identities, mutants, runs, pins, cleanup')
if __name__=='__main__':main()
