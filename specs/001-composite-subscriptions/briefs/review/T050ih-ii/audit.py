"""Review saved runner/campaign evidence without rerunning checks."""
from pathlib import Path
import hashlib,json,importlib.util,re
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    run=Path(json.loads((HERE/'run-inputs.json').read_text())[-1]['run_dir'])
    manifest=json.loads((run/'manifest.json').read_text());result=json.loads((run/'result.json').read_text());log=(run/'check.log').read_text()
    assert not (run/'reviewed.json').exists()
    assert result['outcome']=='passed' and result['exit_code']==0 and not result['source_changed']
    assert manifest['thread_id']=='mcp:launch:1098a4ae06072a4ddda653d480d6e917cb14238e167f5003ceff27432645c4d3'
    assert manifest['timeout_seconds']==1800 and manifest['kill_grace_seconds']==15
    for p,h in manifest['source']['files_sha256'].items():assert digest(ROOT/p)==h,p
    evidence=json.loads((HERE/'evidence.json').read_text())
    for p,h in evidence['hashes'].items():assert digest(ROOT/p)==h,p
    spec=importlib.util.spec_from_file_location('variants',HERE/'variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    variants=list(mod.variants(*[(ROOT/p).read_text() for p in mod.SOURCES]));assert len(variants)==len(evidence['records'])==25
    for (name,*texts),rec in zip(variants,evidence['records']):
        assert name==rec['name']
        assert rec['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(mod.SOURCES,texts)}
        if name=='reference':assert rec['cases']==101 and not rec['failed_ids']
        else:assert rec['disposition']=='killed' and len(rec['failed_ids'])==1 and rec['failure_messages']
    paths=re.findall(r'/tmp/T050ih-ii-review-[a-z0-9_]+',json.dumps(evidence));assert paths and all(not Path(p).exists() for p in paths)
    (HERE/'campaign-audit.json').write_text(json.dumps({'reference':101,'kills':24,'source_changed':False,'mutant_hashes_reconstructed':True,'records':{p:digest(run/p) for p in ['manifest.json','result.json','check.log']},'pins':evidence['hashes']},indent=2));print('101 reference passes; 24 valid assertion kills; exact mutant/source identity and cleanup verified')
if __name__=='__main__':main()
