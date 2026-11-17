"""Reconstruct incomplete excluded campaign; no counts accepted."""
from pathlib import Path
import hashlib,importlib.util,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 e=json.loads((HERE/'excluded-evidence.json').read_text());spec=importlib.util.spec_from_file_location('excludedvariants',HERE/'excluded-variants.py');v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
 vs=list(v.variants(*((ROOT/p).read_text() for p in v.SOURCES)))
 assert len(e['records'])==19 and len(vs)==30
 for rec,(name,*sources) in zip(e['records'],vs):assert rec['name']==name and rec['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(v.SOURCES,sources)}
 for p,h in e['hashes'].items():
  path=ROOT/p
  if path==HERE/'verify.py':path=HERE/'excluded-verify.py'
  assert sha(path)==h,p
 assert sha(ROOT/'tests/integration/test_composite_telegram_service_destruction.py')==sha(HERE/'excluded-test.py.txt')
 assert not Path(e['scratch']).exists()
 assert vs[len(e['records'])][0]=='wrong_revoke_user'
 print('excluded audit PASS:19 partial records/30 planned identities; next wrong_revoke_user selection invalid; zero accepted counts')
if __name__=='__main__':main()
