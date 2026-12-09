"""Independent audit of every mutation's edit, raw assertions and passing controls."""
from pathlib import Path
import ast
import hashlib
import json
import xml.etree.ElementTree as ET

from mutations import SOURCES, variants

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
read = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    evidence = read(HERE / 'mutation-evidence.json')
    definitions = list(variants({p: (ROOT / p).read_text() for p in SOURCES}))
    records = evidence['records']
    assert len(definitions) == 72 and len(records) == 73
    assert evidence['scratch_cleaned'] and not Path(evidence['scratch']).exists()
    assert all(sha(ROOT / p) == digest for p, digest in evidence['inputs'].items())
    logs = Path(evidence['logs'])
    audit, diagnostics = [], {}
    def inspect(record):
        xml = logs / (record['name']+'.xml')
        log = logs / (record['name']+'.log')
        assert sha(xml) == record['junit_sha256'] and sha(log) == record['log_sha256']
        diagnostics.update({str(xml):sha(xml),str(log):sha(log)})
        tree = ET.parse(xml)
        assert not list(tree.iter('error')) and not list(tree.iter('skipped'))
        cases = list(tree.iter('testcase'))
        failed = {c.get('classname')+'::'+c.get('name'): c.find('failure').get('message','') for c in cases if c.find('failure') is not None}
        assert failed == record['failures'] and len(cases) == record['cases']
        return cases, failed
    baseline, failed = inspect(records[0])
    assert len(baseline) == evidence['baseline_passes'] == 48 and not failed
    for definition, record in zip(definitions, records[1:]):
        name, edits, selected, rule = definition
        assert name == record['name'] and record['disposition'] == 'killed'
        assert set(record['edits']) == set(edits)
        for p, source in edits.items():
            ast.parse(source)
            assert hashlib.sha256(source.encode()).hexdigest() == record['edits'][p]
        cases, failed = inspect(record)
        wanted = {n.split('::')[0][:-3].replace('/','.')+'::'+'::'.join(n.split('::')[1:]) for n in selected}
        actual = {c.get('classname')+'::'+c.get('name') for c in cases}
        assert actual == wanted and failed and set(failed) <= wanted
        for reason in failed.values():
            assert reason.startswith(('AssertionError','assert ','Failed: DID NOT RAISE','ValueError: composite_unsupported')), (name, reason)
        audit.append({'id':name,'rule':rule,'relevant_failed_assertions':failed,'disposition':'valid kill'})
    cases, failed = inspect(evidence['prechange'])
    assert len(cases) == 22 and len(failed) == 13
    assert all(v.startswith(('AssertionError','Failed: DID NOT RAISE')) for v in failed.values())
    result = {'production_baseline_passes':48,'mutations':72,'valid_kills':72,'survivors':0,'invalids':0,
              'new_tests_original_replay':{'cases':22,'intended_missing_guard_failures':13,'positive_controls':9},
              'scratch_cleaned':True,'source_and_artifacts_unchanged':True,'records':audit}
    (HERE/'mutation-review.json').write_text(json.dumps(result,indent=2)+'\n')
    (HERE/'mutation-saved-diagnostics.json').write_text(json.dumps({'files':diagnostics},indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='records'}))


if __name__ == '__main__':
    main()
