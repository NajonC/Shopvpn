"""Independently audit planned real-source mutation identities and raw JUnit outcomes."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    plan = json.loads((HERE / 'mutation-plan.json').read_text())
    evidence = json.loads((HERE / 'mutation-evidence.json').read_text())
    logs = Path(evidence['logs'])
    records = evidence['records']
    assert len(records) == 67 and len(plan) == 66
    assert [p['id'] for p in plan] == [r['name'] for r in records[1:]]
    results = []
    for row in [evidence['prechange'], *evidence['focused'], *records]:
        xml = logs / (row['name'] + '.xml')
        log = logs / (row['name'] + '.log')
        assert sha(xml) == row['junit_sha256'] and sha(log) == row['log_sha256']
        tree = ET.parse(xml)
        cases = list(tree.iter('testcase'))
        ids = [c.get('classname') + '::' + c.get('name') for c in cases]
        assert len(ids) == len(set(ids)) == row['cases']
        assert not list(tree.iter('error')) and not list(tree.iter('skipped'))
        failures = {c.get('classname') + '::' + c.get('name'): c.find('failure').get('message', '')
                    for c in cases if c.find('failure') is not None}
        assert failures == row['failures']
        traces = [c.find('failure').text or '' for c in cases if c.find('failure') is not None]
        if row['name'] == 'original-code-new-tests':
            assert len(cases) == 49 and len(failures) == 23
            assert all(('test_composite_t053_p19' in k or 'test_composite_t053_p20' in k) for k in failures)
        elif row['name'].startswith('focused-'):
            assert not failures and row['exit_code'] == 0
            assert len(cases) == (226 if row['name'] == 'focused-P19' else 717)
        elif row['name'] == 'unmodified-production':
            assert len(cases) == 219 and not failures and row['exit_code'] == 0
        else:
            assert failures and row['exit_code'] == 1 and row['disposition'] == 'killed'
            assert all('tests/integration/test_composite_' in t for t in traces)
            assert all(m.startswith(('AssertionError', 'assert ', 'Failed: DID NOT RAISE ValueError', 'ValueError: composite_unsupported')) for m in failures.values())
            assert not any(any(e in t for e in ['SyntaxError:', 'ImportError:', 'ModuleNotFoundError:', 'OperationalError:', 'FixtureLookupError:']) for t in traces)
            if row['name'].startswith('P20-custom-late-'):
                tool = row['name'].removeprefix('P20-custom-late-')
                assert any(k.endswith('[True-' + tool + ']') for k in failures), (row['name'], failures)
                selected_failure = next(c.find('failure') for c in cases if (c.get('classname') + '::' + c.get('name')).endswith('[True-' + tool + ']'))
                assert 'reads == []' in (selected_failure.text or ''), (row['name'], selected_failure.text)
            results.append({'id': row['name'], 'rule': row['rule'], 'disposition': 'valid kill',
                            'failed_ids': list(failures), 'reason_examples': [m.splitlines()[0] for m in failures.values()],
                            'tracebacks_verified_in_raw_junit': True})
    assert not Path(evidence['scratch']).exists() and evidence['scratch_cleaned']
    result = {'baseline_passes': 219, 'focused_passes': 943, 'prechange_cases': 49, 'prechange_intended_failures': 23,
              'prechange_valid_controls': 26, 'mutations': 66, 'valid_kills': 66,
              'survivors': 0, 'invalids': 0, 'scratch_cleaned': True,
              'raw_logs': str(logs), 'raw_files_rehashed': 140, 'records': results}
    (HERE / 'mutation-review.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'records'}))


if __name__ == '__main__':
    main()
