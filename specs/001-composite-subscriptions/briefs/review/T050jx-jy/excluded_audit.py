"""Reconstruct excluded partial/complete campaign source identities; counts never accepted."""
from pathlib import Path
import hashlib,importlib.util,json,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def main():
 reviewed=[]
 for packet,prefix in [('T050jv-jw','excluded-'),('T050jx-jy','excluded-'),('T050jx-jy','excluded2-')]:
  directory=HERE.parent/packet;e=json.loads((directory/(prefix+'evidence.json')).read_text())
  spec=importlib.util.spec_from_file_location('excluded_variant',directory/(prefix+'variants.py'));mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
  vs=list(mod.variants(*((ROOT/f).read_text() for f in mod.SOURCES)))
  for f,h in e['hashes'].items():
   path=directory/(prefix+'test.py.txt') if f.startswith('tests/integration/test_composite_reseller_') else directory/(prefix+Path(f).name) if f in [str(directory/'variants.py'),str(directory/'verify.py')] else ROOT/f
   # directory is absolute; original evidence paths are repository-relative.
   if f.endswith('/'+packet+'/variants.py'):path=directory/(prefix+'variants.py')
   if f.endswith('/'+packet+'/verify.py'):path=directory/(prefix+'verify.py')
   assert hashlib.sha256(path.read_bytes()).hexdigest()==h,(f,path)
  for record,(name,*texts) in zip(e['records'],vs):
   assert record['name']==name and record['source_sha256']=={f:hashlib.sha256(s.encode()).hexdigest() for f,s in zip(mod.SOURCES,texts)}
  assert len(e['records'])<=len(vs) and not Path(e['scratch']).exists()
  reviewed.append({'packet':packet,'prefix':prefix,'reconstructed_records':len(e['records']),'disposition':'Excluded entirely; zero accepted executions/kills'})
 (HERE/'excluded-audit.json').write_text(json.dumps(reviewed,indent=2));print('Excluded campaign identities reconstructed; no counts accepted')
if __name__=='__main__':main()
