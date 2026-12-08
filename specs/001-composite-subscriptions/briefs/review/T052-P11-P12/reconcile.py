"""Independent saved-XML reconciliation; never re-executes or substitutes test cases."""
from pathlib import Path
import collections
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PRIOR = HERE.with_name('T052-P09-P10')
RUN = Path('/home/nojan/.local/state/shopvpn-verification/740f1e9e3e5d4cce8d9d969b2b62b256')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text())
write = lambda n, v: (HERE/n).write_text(json.dumps(v, indent=2)+'\n')


def stable(s):
    s = re.sub(r'0x[0-9a-fA-F]+', '<address>', s)
    s = re.sub(r'(?<=\.\.\.)[0-9a-f]{4,}(?=>)', '<address>', s)
    s = re.sub(r'/tmp/t052-batch[3456]-full-source-[^/]+', '<scratch>', s)
    s = re.sub(r'/tmp/t052-batch[3456]-ful(?=\.\.\.)', '<scratch-prefix>', s)
    s = re.sub(r'/tmp/pytest-of-[^/]+/pytest-\d+', '<pytest>', s)
    s = re.sub(r'pytest-state-\d+', 'pytest-state-<partition>', s)
    s = re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}', '<datetime>', s)
    return re.sub(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?', '<datetime>', s)


def cases(path):
    tree = ET.parse(path)
    assert not list(tree.iter('error')) and not list(tree.iter('skipped')), path
    rows = list(tree.iter('testcase'))
    result = {c.get('classname')+'::'+c.get('name'): c for c in rows}
    assert len(result) == len(rows), path
    return result


def failures(items):
    return {k:c.find('failure').get('message','') for k,c in items.items() if c.find('failure') is not None}


def main():
    manifest, result = read(RUN/'manifest.json'), read(RUN/'result.json')
    assert result['outcome']=='failed' and result['exit_code']==1 and not result['source_changed'] and not result['error']
    assert "config[\"baseline\"]" in (RUN/'check.log').read_text() and 'FileNotFoundError' in (RUN/'check.log').read_text()
    assert manifest['thread_id']==read(HERE/'entry.json')['thread_id'] and manifest['timeout_seconds']==1800 and manifest['kill_grace_seconds']==15
    config = read(HERE/'full-config.json')
    original = read(HERE/'full-attempt-config.json')
    assert config==original | {'support_files': original['support_files']+[original['baseline']]}
    special = str(HERE/'full-config.json')
    for p,h in manifest['source']['files_sha256'].items():
        assert sha(HERE/'full-attempt-config.json' if p==special else Path(p))==h, p
    inputs = read(HERE/'full-inputs.json')
    for p,h in inputs['inputs'].items():
        assert sha(HERE/'full-attempt-config.json' if (ROOT/p)==Path(special) else ROOT/p)==h, p
    assert inputs['runtime_stable'] and inputs['runtime_identity_begin']==inputs['runtime_identity_end']==read(HERE/'runtime-baseline-batch5.json')['identity_sha256']
    assert inputs['scratch_cleaned'] and not Path(inputs['scratch']).exists()
    diagnostics = Path(inputs['diagnostics'])
    snapshot=read(HERE/'saved-diagnostics.json')
    assert all(sha(diagnostics/p)==h for p,h in snapshot['files'].items())
    collection=read(diagnostics/'collection.json');collected=set(collection['ids'])
    assert len(collected)==len(collection['ids'])==24071
    assert hashlib.sha256('\n'.join(sorted(collected)).encode()).hexdigest()==collection['ids_sha256']
    processes=read(diagnostics/'part-processes.json')
    assert len(processes)==8 and all('1048576              1048576' in p['limits'] and 'shopvpn-t052-b6-' in p['cgroup'] for p in processes)
    union={};partitions=[]
    for i in range(8):
        rows=cases(diagnostics/f'part{i}.xml');assert len(rows)==collection['partition_counts'][i]
        expected=set()
        for selected in collection['partitions'][i]:
            path,*node=selected.split('::');prefix=path[:-3].replace('/','.')
            expected.update({prefix+'::'+'::'.join(node)} if node else {k for k in collected if k.startswith(prefix+'::') or k.startswith(prefix+'.')})
        assert set(rows)==expected and not set(rows)&set(union)
        union.update(rows);partitions.append(len(rows))
    assert set(union)==collected
    failed=failures(union);old=read(PRIOR/'offline-failures.json')
    assert len(failed)==1599 and not set(failed)-set(old)
    resolved={k:old[k] for k in sorted(set(old)-set(failed))}
    required=read(PRIOR/'T052-remaining-callers.json')
    assert len(resolved)==53 and set(resolved)==set(required)
    changes={k:{'before':old[k],'after':v} for k,v in failed.items() if stable(old[k])!=stable(v)}
    assert not changes, changes
    prior_collection=read(Path(read(PRIOR/'full-inputs.json')['diagnostics'])/'collection.json')
    assert len(prior_collection['ids'])==24036 and set(prior_collection['ids'])<=collected
    new=collected-set(prior_collection['ids']);assert len(new)==35 and not new&set(failed)
    assert len([k for k in new if 't052_p11_' in k])==13 and len([k for k in new if 't052_p12_' in k])==22
    chars={k:v for k,v in union.items() if k.startswith('tests.characterization.')}
    factory={k:v for k,v in union.items() if k.startswith('tests.contract.test_provider_factory_legacy::')}
    assert len(chars)==588 and len(factory)==53 and not failures(chars) and not failures(factory)
    prior_map=read(PRIOR/'remaining-task-map.json');remaining={k:prior_map[k] for k in sorted(failed)}
    counts=dict(collections.Counter('/'.join(v) for v in remaining.values()))
    assert counts=={'T053':1482,'T052':15,'T052/T053':102},counts
    resolved_map={k:{'historical_tasks':prior_map[k],'audited_tasks':['T052','T053'],'packet':'T052-P11' if 'dedicated_' in k else 'T052-P12','before':old[k],'resolution':'Independent caller admission refuses before FSM/token/claim/registration/grant/completion' if 'dedicated_' in k else 'Owned typed Telegram deletion admission refuses before publication/provider/owned deletion; origin, reverse and hidden rows covered'} for k in resolved}
    by_packet=dict(collections.Counter(v['packet'] for v in resolved_map.values()));assert by_packet=={'T052-P11':25,'T052-P12':28}
    # Independently regenerate transforms and check each raw mutation diagnostic.
    mutations=read(HERE/'mutation-evidence.json');assert mutations['mutations']==mutations['killed']==46 and mutations['baseline_passes']==83 and mutations['survivors']==mutations['invalids']==0
    assert mutations['scratch_cleaned'] and not Path(mutations['scratch']).exists()
    assert all(sha(ROOT/p)==h for p,h in mutations['inputs'].items())
    sys.path.insert(0,str(HERE));from mutations import SOURCES,variants
    baseline={p:(ROOT/p).read_text() for p in SOURCES};variants_by_name={n:(p,s,t) for n,p,s,t in variants(baseline)}
    assert len(variants_by_name)==46
    for record in mutations['records']+[mutations['prechange']]:
        logs=Path(mutations['logs']);xml=logs/(record['name']+'.xml')
        assert sha(xml)==record['junit_sha256'] and sha(logs/(record['name']+'.log'))==record['log_sha256']
        rows=cases(xml);assert len(rows)==record['cases'] and failures(rows)==record['failures']
        if record['name'] in variants_by_name:
            p,s,targets=variants_by_name[record['name']]
            assert sha(ROOT/p)==hashlib.sha256(baseline[p].encode()).hexdigest()
            assert record['source_sha256']==hashlib.sha256(s.encode()).hexdigest() and record['path']==p
            assert record['disposition']=='killed' and record['exit_code']==1 and record['failures'] and not record['invalids']
            assert record['command'][4:record['command'].index('--network=deny')]==targets
    assert mutations['prechange']['cases']==35 and len(mutations['prechange']['failures'])==19
    for n,v in [('offline-failures.json',failed),('resolved-failures.json',resolved),('changed-failures.json',changes),('full-message-deltas.json',changes),('remaining-task-map.json',remaining),('resolved-task-map.json',resolved_map)]:write(n,v)
    summary={'execution_run_id':manifest['run_id'],'execution_command_outcome':'failed after all partitions, comparison support artifact missing','accepted_saved_execution_after_independent_reconciliation':True,'comparator_only_amendment':'full-config support_files includes prior failure ledger; source/tests/runtime unchanged','source_and_tests_unchanged':True,'cases':len(union),'passes':len(union)-len(failed),'remaining_failures':len(failed),'resolved_failures':len(resolved),'resolved_by_packet':by_packet,'new_tests':len(new),'new_failures':0,'reviewed_downstream_diagnostic_changes':0,'historical_remaining_by_task':counts,'effective_remaining_T052_obligations':0,'effective_remaining_by_task':{'T053':1599},'partitions':partitions,'ids_sha256':collection['ids_sha256'],'characterization_passes':588,'provider_factory_passes':53,'errors':0,'skips':0,'production_mutation_baseline_passes':83,'valid_mutants_killed':46,'survivors':0,'invalid_mutations':0,'prepacket_new_cases':35,'prepacket_new_expected_failures':19,'prepacket_new_controls':16,'runtime_stable':True,'scratch_cleaned':True,'diagnostics':str(diagnostics),'full_inputs_sha256':sha(HERE/'full-inputs.json'),'mutation_evidence_sha256':sha(HERE/'mutation-evidence.json'),'all_prior_passing_cases_preserved':True}
    write('offline-review.json',summary);write('reconciled-offline-review.json',summary)
    print(json.dumps(summary),flush=True)

if __name__=='__main__':main()
