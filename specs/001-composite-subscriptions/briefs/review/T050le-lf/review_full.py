"""Independent saved-result acceptance, no suite execution."""
from pathlib import Path
import json,hashlib,sys,xml.etree.ElementTree as ET
from full import stable
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def review(runpath):
 run=Path(runpath);manifest=json.loads((run/'manifest.json').read_text());result=json.loads((run/'result.json').read_text());log=(run/'check.log').read_text()
 assert result['outcome']=='passed' and result['source_changed'] is False and result['exit_code']==0
 inputs=json.loads((HERE/'full-inputs.json').read_text());out=Path(inputs['diagnostics']);config=json.loads((HERE/'full-config.json').read_text())
 assert inputs['scratch_cleaned'] and not Path(inputs['scratch']).exists()
 for p,h in inputs['inputs'].items():assert sha(ROOT/p)==h,p
 cases=[]
 for i in range(2):
  xml=ET.parse(out/f'part{i}.xml');assert not list(xml.iter('error'))+list(xml.iter('skipped'));cases+=list(xml.iter('testcase'))
 ids=[c.get('classname')+'::'+c.get('name') for c in cases];collection=json.loads((out/'collection.json').read_text())
 assert len(set(ids))==len(ids) and sorted(ids)==collection['ids']
 failures={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message') for c in cases if c.find('failure') is not None}
 old=json.loads((ROOT/config['baseline']).read_text());new=json.loads((HERE/'expected_failures.json').read_text());assert not set(old)&set(new)
 expected={**old,**new};assert set(failures)==set(expected)
 assert all(stable(v)==stable(expected[k]) for k,v in failures.items())
 report=json.loads((HERE/'offline-review.json').read_text());assert len(cases)==report['cases'] and len(failures)==report['declared_failures']
 assert report['characterization_passes']==588 and report['provider_factory_passes']==53
 assert collection['ids_sha256']==hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest()==report['ids_sha256']
 assert all(sha(out/n)==h for n,h in report['diagnostic_hashes'].items())
 record={'manifest':manifest,'result':result,'disposition':'accepted_complete_offline','independent_exact_collection_and_failure_reason_review':True,'tested_identities_verified':True,'summary':report}
 (HERE/'full-run-review.json').write_text(json.dumps(record,indent=2)+'\n')
 print({k:report[k] for k in ['cases','passes','declared_failures','ids_sha256']})
if __name__=='__main__':review(sys.argv[1])
