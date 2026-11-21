"""Owner acceptance identity audit; includes excluded whole campaign inputs."""
from pathlib import Path
import hashlib,json,importlib.util
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 sp=importlib.util.spec_from_file_location('finalvariants',HERE/'variants.py');v=importlib.util.module_from_spec(sp);sp.loader.exec_module(v)
 variants=list(v.variants(*((ROOT/p).read_text() for p in v.SOURCES)))
 for evidence,complete in [('evidence.json',True),('excluded2-evidence.json',False),('superseded3-evidence.json',True)]:
  e=json.loads((HERE/evidence).read_text());assert not Path(e['scratch']).exists()
  assert len(e['records'])==len(variants) if complete else len(e['records'])<len(variants)
  for r,(n,*ss) in zip(e['records'],variants):
   assert n==r['name'] and r['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(v.SOURCES,ss)}
  if evidence=='evidence.json':
   for p,h in e['hashes'].items():assert sha(ROOT/p)==h,p
 for row in json.loads((HERE/'run-inputs.json').read_text()):
  d=Path(row['run_dir']);m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text())
  assert m==row['manifest'] and r==row['result'] and m['source']==r['source_after'] and not r['source_changed']
  assert m['timeout_seconds']==1800 and m['kill_grace_seconds']==15 and m['thread_id']=='mcp:launch:04607c136a70329910e8e8140c6f847823b7008cfd0a620635d895ef0de58d41'
  assert (d/'reviewed.json').exists()
  for p,h in m['source']['files_sha256'].items():assert sha(ROOT/row.get('preserved_files',{}).get(p,p))==h,p
 for name in ['inventory-pins.json','protected.json']:
  for p,h in json.loads((HERE/name).read_text()).items():
   if name=='protected.json' and p=='specs/001-composite-subscriptions/tasks.md':continue
   assert sha(ROOT/p)==h,p
 assert not Path(json.loads((HERE/'offline-output.json').read_text())['scratch']).exists()
 assert json.loads((HERE/'offline-review.json').read_text())['scratch_deleted']
 print('closing audit PASS: all generated identities, accepted/excluded runs, protected hashes, pins, cleanup')
if __name__=='__main__':main()
