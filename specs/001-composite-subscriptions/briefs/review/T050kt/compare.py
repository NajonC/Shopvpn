"""Independent closure comparison against the accepted complete baseline."""
from pathlib import Path
import hashlib,json,re,sys
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
def stable(message):
    line=re.sub(r'0x[0-9a-fA-F]+','<address>',message.splitlines()[0])
    return re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}', '<datetime>', line)
def main(xml,baseline):
    tree=ET.parse(xml);cases=list(tree.iter('testcase'))
    assert not list(tree.iter('error')) and not list(tree.iter('skipped'))
    ids=[c.get('classname')+'::'+c.get('name') for c in cases]
    assert len(ids)==len(set(ids))
    fail={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None}
    old=json.loads(Path(baseline).read_text())
    new=json.loads((HERE/'expected_failures.json').read_text())
    assert not set(old)&set(new)
    old={**old,**new}
    assert set(fail)==set(old),{'new':sorted(set(fail)-set(old)),'lost':sorted(set(old)-set(fail))}
    mismatch={k:[stable(old[k]),stable(v)] for k,v in fail.items() if stable(v)!=stable(old[k])}
    assert not mismatch,mismatch
    protected=json.loads((HERE/'full-inputs.json').read_text())
    assert not [p for p,h in protected.items() if hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h]
    char=[c for c in cases if c.get('classname').startswith('tests.characterization.')]
    factory=[c for c in cases if c.get('classname')=='tests.contract.test_provider_factory_legacy']
    assert all(c.find('failure') is None for c in char+factory)
    (HERE/'offline-failures.json').write_text(json.dumps(fail,indent=2))
    record={'cases':len(cases),'passes':len(cases)-len(fail),'declared_failures':len(fail),'ids_sha256':hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest(),'characterization_passes':len(char),'provider_factory_passes':len(factory),'errors':0,'skips':0,'stable_reason_mismatches':mismatch,'baseline':baseline,'xml_sha256':hashlib.sha256(Path(xml).read_bytes()).hexdigest()}
    (HERE/'offline-review.json').write_text(json.dumps(record,indent=2))
    print(record,flush=True)
if __name__=='__main__':main(*sys.argv[1:])
