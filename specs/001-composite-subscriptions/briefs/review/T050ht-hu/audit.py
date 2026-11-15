"""Independent saved-campaign identity audit; no verification reruns."""
from pathlib import Path
import hashlib,json,importlib.util,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    runs=json.loads((HERE/'run-inputs.json').read_text());run=Path(runs[0]['run_dir'])
    assert not (run/'reviewed.json').exists()
    manifest=json.loads((run/'manifest.json').read_text());result=json.loads((run/'result.json').read_text());log=(run/'check.log').read_text()
    assert result['outcome']=='passed' and result['exit_code']==0 and not result['source_changed']
    assert manifest['thread_id']=='mcp:launch:a2e9a8d971ffacede0d2a64cd06755b31dfecfc7d570db80a799cce1175e4480'
    assert manifest['timeout_seconds']==1800 and manifest['kill_grace_seconds']==15
    for p,h in manifest['source']['files_sha256'].items():assert digest(ROOT/p)==h,p
    evidence=json.loads((HERE/'evidence.json').read_text())
    for p,h in evidence['hashes'].items():assert digest(ROOT/p)==h,p
    spec=importlib.util.spec_from_file_location('variants',HERE/'variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    variants=list(mod.variants(*[(ROOT/p).read_text() for p in mod.SOURCES]))
    assert len(variants)==len(evidence['records'])==20
    for (name,*texts),rec in zip(variants,evidence['records']):
        assert name==rec['name']
        assert rec['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(mod.SOURCES,texts)}
        if name=='reference':assert rec['cases']==77 and not rec['failed_ids']
        else:assert rec['disposition']=='killed' and len(rec['failed_ids'])==1 and rec['failure_messages']
    import re
    scratch_paths=re.findall(r'/tmp/T050ht-hu-review-[a-z0-9_]+',json.dumps(evidence))
    assert scratch_paths and all(not Path(p).exists() for p in scratch_paths)
    (HERE/'campaign-audit.json').write_text(json.dumps({'reference':77,'kills':19,'source_changed':False,'mutant_hashes_reconstructed':True,'records':{p:digest(run/p) for p in ['manifest.json','result.json','check.log']},'pins':evidence['hashes']},indent=2))
    print('77 reference passes, 19 valid assertion kills; identity and cleanup verified')
if __name__=='__main__':main()
