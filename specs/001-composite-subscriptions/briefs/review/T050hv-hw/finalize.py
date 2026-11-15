"""Review completed full-suite records, exact identities and final tested pins."""
from pathlib import Path
import hashlib,json,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main(xml):
    runs=json.loads((HERE/'run-inputs.json').read_text());run=Path(runs[-1]['run_dir']);m=json.loads((run/'manifest.json').read_text());r=json.loads((run/'result.json').read_text());log=(run/'check.log').read_text()
    assert not (run/'reviewed.json').exists()
    assert r['outcome']=='passed' and r['exit_code']==0 and r['source_changed']==False
    assert m['thread_id']=='mcp:launch:26e9846a42e4e8b78b8231a42178f70fce5d7cfbc7eeebfe5ce826b144f97270' and m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
    for p,h in m['source']['files_sha256'].items():assert sha(ROOT/p)==h,p
    tree=ET.parse(xml);cases=list(tree.iter('testcase'));assert not list(tree.iter('error')) and not list(tree.iter('skipped'))
    chars=[c for c in cases if c.get('classname','').startswith('tests.characterization.')];factory=[c for c in cases if c.get('classname','')=='tests.contract.test_provider_factory_legacy']
    assert len(chars)==588 and len(factory)==53 and not any(c.find('failure') is not None for c in chars+factory)
    # Independent exact failure comparison already performed in saved offline wrapper.
    actual={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None};assert actual==json.loads((HERE/'offline-failures.json').read_text())
    e=json.loads((HERE/'evidence.json').read_text())
    for p,h in e['hashes'].items():assert sha(ROOT/p)==h,p
    records=[]
    for record in runs:
        d=Path(record['run_dir']);records.append({'run_id':record['run_id'],'manifest':json.loads((d/'manifest.json').read_text()),'result':json.loads((d/'result.json').read_text()) if (d/'result.json').exists() else None,'records_sha256':{p:sha(d/p) for p in ['manifest.json','result.json','check.log','reviewed.json'] if (d/p).exists()},'disposition':record.get('disposition','reviewed evidence')})
    audit={'records':records,'xml_sha256':sha(Path(xml)),'log_sha256':sha(Path(xml).with_suffix('.log')),'total':len(cases),'pass':len(cases)-len(actual),'declared_fail':len(actual),'characterization':len(chars),'factory':len(factory),'final_tested_pins':e['hashes'],'offline_pins':m['source']['files_sha256']}
    (HERE/'final-source-audit.json').write_text(json.dumps(audit,indent=2));print(audit['pass'],audit['declared_fail'],'all588 characterization and53 factory pass; identity verified')
if __name__=='__main__':main(*sys.argv[1:])
