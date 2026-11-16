"""Reconstruct tested identity, exact offline failures and inherited evidence pins."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE))
from variants import variants,SOURCES

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    evidence=json.loads((HERE/'evidence.json').read_text())
    for p,h in evidence['hashes'].items():assert sha(ROOT/p)==h,p
    variants_list=list(variants(*((ROOT/p).read_text() for p in SOURCES)))
    assert len(evidence['records'])==len(variants_list)
    for record,(name,*texts) in zip(evidence['records'],variants_list):
        assert record['name']==name
        assert record['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)}
    assert not Path(evidence['scratch']).exists()
    records=json.loads((HERE/'run-inputs.json').read_text())
    for record in records:
        run=Path(record['run_dir']);manifest=json.loads((run/'manifest.json').read_text());result=json.loads((run/'result.json').read_text())
        assert record['manifest']==manifest and record['result']==result
        assert result['outcome']=='passed' and result['source_changed']==False
        assert manifest['source']==result['source_after']
        assert manifest['timeout_seconds']==1800 and manifest['kill_grace_seconds']==15
        assert manifest['thread_id']=='mcp:launch:2b6728e0e2cdf5be59172fa06577eb8b9d977ee9fabef643162f980c139d1cef'
        assert (run/'reviewed.json').exists()
        for p,h in manifest['source']['files_sha256'].items():assert sha(ROOT/p)==h,p
    for p,h in json.loads((HERE/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==h,p
    for p,h in json.loads((HERE/'protected.json').read_text()).items():
        if p!='specs/001-composite-subscriptions/tasks.md':assert sha(ROOT/p)==h,p
    print('closing audit PASS: source/test/tool/mutants/run identities and inherited pins')
if __name__=='__main__':main()
