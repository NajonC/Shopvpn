"""Independently rebuild real edits and validate raw mutation assertion failures."""
from pathlib import Path
import ast
import hashlib
import json
import xml.etree.ElementTree as ET
from mutations import SOURCES, variants

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p:json.loads(p.read_text())


def raw(record, logs):
    name = record['name']
    assert sha(logs / (name + '.xml')) == record['junit_sha256']
    assert sha(logs / (name + '.log')) == record['log_sha256']
    tree = ET.parse(logs / (name + '.xml'))
    assert not list(tree.iter('error')) and not list(tree.iter('skipped'))
    rows = list(tree.iter('testcase'))
    ids = [c.get('classname')+'::'+c.get('name') for c in rows]
    assert len(ids) == len(set(ids)) == record['cases']
    failures = {c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in rows if c.find('failure') is not None}
    assert failures == record['failures']
    assert record['exit_code'] == bool(failures)
    return ids, failures


def main():
    evidence = read(HERE / 'mutation-evidence.json')
    assert evidence['scratch_cleaned'] and not Path(evidence['scratch']).exists()
    assert all(sha(ROOT / p) == h for p,h in evidence['inputs'].items())
    logs = Path(evidence['logs'])
    ids, pre = raw(evidence['prechange'], logs)
    assert len(ids) == 517 and len(pre) == 244
    assert all(v.startswith('Failed: DID NOT RAISE HTTPException') for v in pre.values())
    baseids, failed = raw(evidence['records'][0], logs)
    assert not failed and len(baseids) == 49
    baseline = {p:(ROOT/p).read_text() for p in SOURCES}
    regenerated = list(variants(baseline))
    assert len(regenerated) == 44 and len(evidence['records']) == 45
    plan = read(HERE/'mutation-plan.json')
    dispositions = []
    for (name,edits,selected,rule),record,planned in zip(regenerated,evidence['records'][1:],plan):
        assert name == record['name'] == planned['id'] and rule == record['rule'] == planned['rule']
        hashes = {p:hashlib.sha256(source.encode()).hexdigest() for p,source in edits.items()}
        assert hashes == record['edits'] == planned['edits']
        for path,source in edits.items():
            assert source != baseline[path]
            ast.parse(source)
        assert selected == planned['tests']
        caseids, failed = raw(record,logs)
        expected = {n.split('.py::')[0].replace('/','.')+'::'+n.split('.py::')[1] for n in selected}
        assert set(caseids) == expected and failed and set(failed) <= expected
        assert all(m.startswith(('AssertionError','assert ','Failed: DID NOT RAISE HTTPException','fastapi.exceptions.HTTPException: 403: composite_unsupported')) for m in failed.values()),failed
        assert record['disposition'] == 'killed' and not record['invalids']
        dispositions.append({'id':name,'rule':rule,'edits':hashes,'tests':selected,'relevant_failures':failed,'disposition':'valid kill'})
    result = {'baseline_passes':len(baseids),'valid_kills':len(dispositions),'survivors':0,'invalids':0,
        'prechange_cases':517,'prechange_expected_failures':244,'prechange_controls':273,
        'redundancy':'Invoice row marker has two independent checks; combined-loss mutant removes both and is killed.',
        'scratch_cleaned':True,'logs':str(logs),'mutations':dispositions}
    (HERE/'mutation-review.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='mutations'}),flush=True)


if __name__ == '__main__':
    main()
