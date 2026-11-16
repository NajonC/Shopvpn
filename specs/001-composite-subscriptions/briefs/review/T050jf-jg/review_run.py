"""Reconstruct campaign and runner identities before recording disposition."""
from pathlib import Path
import hashlib,importlib.util,json,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def review(run_dir,evidence_file='evidence.json',variant_file='variants.py'):
    d=Path(run_dir);m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text())
    assert not (d/'reviewed.json').exists()
    assert r['outcome']=='passed' and r['exit_code']==0 and r['error'] is None and r['source_changed']==False
    assert m['thread_id']=='mcp:launch:d73eaa1d60cb46ed7bfe4291e88dcf0a58af475b497c19a09d0b226ce94be153'
    assert m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
    for p,v in m['source']['files_sha256'].items():assert sha(ROOT/p)==v,p
    for p,v in json.loads((HERE/'protected.json').read_text()).items():assert sha(ROOT/p)==v,p
    for p,v in json.loads((HERE/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==v,p
    e=json.loads((HERE/evidence_file).read_text())
    for p,v in e['hashes'].items():assert sha(ROOT/p)==v,p
    sys.path.insert(0,str(HERE));spec=importlib.util.spec_from_file_location('review_variants',HERE/variant_file);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    variants=list(module.variants(*((ROOT/p).read_text() for p in module.SOURCES)))
    assert len(variants)==len(e['records']) and not Path(e['scratch']).exists()
    for (name,*texts),record in zip(variants,e['records']):
        assert record['name']==name and record['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(module.SOURCES,texts)}
        assert record['disposition']==('passed' if name=='reference' else 'killed')
    print('identity verified',len(variants),'variants; scratch removed; protected and inventory hashes match')
if __name__=='__main__':review(*sys.argv[1:])
