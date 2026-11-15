"""Independently reconstruct each mutant and verify pinned source and runner identity."""
from pathlib import Path
import json,hashlib,importlib.util,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    run=Path(json.loads((HERE/'run-inputs.json').read_text())[-1]['run_dir']);m=json.loads((run/'manifest.json').read_text());r=json.loads((run/'result.json').read_text());log=(run/'check.log').read_text()
    assert not (run/'reviewed.json').exists()
    assert r['outcome']=='passed' and r['exit_code']==0 and not r['source_changed']
    assert m['thread_id']=='mcp:launch:a7f3534489ae5bb262c2c28ae95bdb2cd02541f6b7884d37854d3157ffba84f1' and m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
    for p,v in m['source']['files_sha256'].items():assert sha(ROOT/p)==v,p
    for p,v in json.loads((HERE/'inventory-pins.json').read_text()).items():assert sha(ROOT/p)==v,p
    e=json.loads((HERE/'evidence.json').read_text())
    for p,v in e['hashes'].items():assert sha(ROOT/p)==v,p
    spec=importlib.util.spec_from_file_location('variants',HERE/'variants.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    variants=list(mod.variants(*[(ROOT/p).read_text() for p in mod.SOURCES]));assert len(variants)==len(e['records'])
    for (name,*texts),rec in zip(variants,e['records']):
        assert name==rec['name'] and rec['source_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(mod.SOURCES,texts)}
        if name=='reference':assert rec['cases']==73 and not rec['failed_ids']
        else:
            assert rec['disposition']=='killed' and len(rec['failed_ids'])==1 and rec['failure_messages']
            if name in ['status_guard_sql','lost_claim_sql']:assert rec['failed_ids'][0].endswith('test_admin_topup_fault_retry[lost_claim-dict]')
    assert not Path(e['scratch']).exists()
    (HERE/'campaign-audit.json').write_text(json.dumps({'reference':e['records'][0]['cases'],'kills':len(e['records'])-1,'mutant_hashes_reconstructed':True,'source_changed':False,'scratch_cleaned':True,'pins':e['hashes'],'records':{p:sha(run/p) for p in ['manifest.json','result.json','check.log']}},indent=2))
    print('Accepted reference',e['records'][0]['cases'],'independent valid kills',len(e['records'])-1)
if __name__=='__main__':main()
