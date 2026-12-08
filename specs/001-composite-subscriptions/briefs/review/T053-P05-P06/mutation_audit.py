"""Independently reconstruct mutation edits and compare raw diagnostics with evidence."""
from pathlib import Path
import hashlib,json,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text())
RUN=Path('/home/nojan/.local/state/shopvpn-verification/4c75d4a16d0b42da93b538d6c3628eac')


def main():
    manifest,result=read(RUN/'manifest.json'),read(RUN/'result.json')
    assert result['outcome']=='passed' and result['exit_code']==0 and not result['error'] and not result['source_changed']
    assert manifest['thread_id']==read(HERE/'entry.json')['worker_thread_id']
    assert manifest['timeout_seconds']==1800 and manifest['kill_grace_seconds']==15
    assert all(sha(Path(p))==h for p,h in manifest['source']['files_sha256'].items())
    evidence=read(HERE/'mutation-evidence.json')
    assert all(sha(ROOT/p)==h for p,h in evidence['inputs'].items())
    assert evidence['mutations']==evidence['killed']==40 and evidence['survivors']==evidence['invalids']==0
    assert evidence['scratch_cleaned'] and not Path(evidence['scratch']).exists()
    sys.path.insert(0,str(HERE));from mutations import SOURCES,variants
    generated={n:(p,s,t) for n,p,s,t in variants({p:(ROOT/p).read_text() for p in SOURCES})}
    assert len(generated)==40
    rows=[]
    for record in [*evidence['records'],evidence['prechange']]:
        logs=Path(evidence['logs']);xml=logs/(record['name']+'.xml')
        assert sha(xml)==record['junit_sha256'] and sha(logs/(record['name']+'.log'))==record['log_sha256']
        tree=ET.parse(xml);assert not list(tree.iter('error')) and not list(tree.iter('skipped'))
        cases=list(tree.iter('testcase'));failed={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None}
        assert len(cases)==record['cases'] and failed==record['failures'] and not record['invalids']
        if record['name'] in generated:
            p,s,targets=generated[record['name']]
            assert record['path']==p and record['source_sha256']==hashlib.sha256(s.encode()).hexdigest()
            assert record['command'][4:record['command'].index('--network=deny')]==targets
            assert record['disposition']=='killed' and record['exit_code']==1 and failed
            assert all(v.startswith(('AssertionError','assert ')) for v in failed.values())
            rows.append({'id':record['name'],'source_path':p,'mutated_source_sha256':record['source_sha256'],'relevant_failed_assertions':failed,'disposition':'killed'})
    assert len(rows)==40
    assert evidence['records'][0]['name']=='unmodified-production' and evidence['records'][0]['cases']==39 and not evidence['records'][0]['failures']
    assert evidence['prechange']['cases']==240 and len(evidence['prechange']['failures'])==78
    out={'run_id':manifest['run_id'],'review':'accepted; all real edits applied, baseline passed, each kill is a relevant assertion','baseline_passes':39,'mutations':40,'valid_kills':40,'survivors':0,'invalids':0,'prechange_cases':240,'prechange_expected_failures':78,'prechange_controls':162,'source_stable':True,'scratch_cleaned':True,'raw_diagnostics':evidence['logs'],'records':rows}
    (HERE/'mutation-review.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({k:v for k,v in out.items() if k!='records'}))


if __name__=='__main__':main()
