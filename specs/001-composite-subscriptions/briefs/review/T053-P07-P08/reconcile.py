"""Independent raw eight-partition collection/failure and mutation reconciliation."""
from pathlib import Path
import ast,collections,hashlib,json,re,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
PRIOR=HERE.with_name('T053-P05-P06')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text())
write=lambda n,v:(HERE/n).write_text(json.dumps(v,indent=2)+'\n')


def stable(s):
    s=re.sub(r'0x[0-9a-fA-F]+','<address>',s)
    s=re.sub(r'(?<=\.\.\.)[0-9a-f]{4,}(?=>)','<address>',s)
    s=re.sub(r'/tmp/t05[23]-batch\d+-full-source-[^/]+','<scratch>',s)
    s=re.sub(r'/tmp/t05[23]-batch\d+-ful(?=\.\.\.)','<scratch-prefix>',s)
    s=re.sub(r'/tmp/t05[23]-(?=\.\.\.)','<scratch-prefix>',s)
    s=re.sub(r'/tmp/pytest-of-[^/]+/pytest-\d+','<pytest>',s)
    s=re.sub(r'pytest-state-\d+','pytest-state-<partition>',s)
    s=re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}','<datetime>',s)
    return re.sub(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?','<datetime>',s)


def cases(path):
    tree=ET.parse(path);assert not list(tree.iter('error')) and not list(tree.iter('skipped')),path
    rows=list(tree.iter('testcase'));result={c.get('classname')+'::'+c.get('name'):c for c in rows}
    assert len(result)==len(rows),path
    return result


def failures(rows):
    return {k:c.find('failure').get('message','') for k,c in rows.items() if c.find('failure') is not None}


def main():
    entry = read(HERE / 'entry.json')
    runs = read(HERE / 'verification-runs.json')
    for rid, row in runs.items():
        if not row.get('accepted_for_final_tree', True) or not (row['type'] == 'full8partition' or row['type'].startswith('realproductionmutations')):
            continue
        directory = Path(row['run_dir'])
        manifest, result = read(directory / 'manifest.json'), read(directory / 'result.json')
        assert result['outcome'] == 'passed' and result['exit_code'] == 0 and not result['source_changed'] and not result['error'], (rid, result)
        assert manifest['thread_id'] == entry['worker_id'] and manifest['timeout_seconds'] == 1800 and manifest['kill_grace_seconds'] == 15
        assert all(sha(Path(p)) == h for p, h in manifest['source']['files_sha256'].items())
    inputs = read(HERE / 'full-inputs.json')
    assert all(sha(ROOT / p) == h for p, h in inputs['inputs'].items())
    assert inputs['runtime_stable'] and inputs['runtime_identity_begin'] == inputs['runtime_identity_end'] == read(HERE / 'runtime-baseline-batch5.json')['identity_sha256']
    assert inputs['scratch_cleaned'] and not Path(inputs['scratch']).exists()
    diagnostics = Path(inputs['diagnostics'])
    layout = read(diagnostics / 'collection.json')
    collected = set(layout['ids'])
    assert len(collected) == len(layout['ids']) == 24572
    assert hashlib.sha256('\n'.join(sorted(collected)).encode()).hexdigest() == layout['ids_sha256']
    processes = read(diagnostics / 'part-processes.json')
    assert len(processes) == 8 and all('1048576              1048576' in p['limits'] and 'shopvpn-t053-b4-' in p['cgroup'] for p in processes)
    union, partitions = {}, []
    for i in range(8):
        rows = cases(diagnostics / f'part{i}.xml')
        assert len(rows) == layout['partition_counts'][i]
        expected = set()
        for selected in layout['partitions'][i]:
            path, *node = selected.split('::')
            prefix = path[:-3].replace('/', '.')
            expected.update({prefix + '::' + '::'.join(node)} if node else {k for k in collected if k.startswith(prefix + '::') or k.startswith(prefix + '.')})
        assert set(rows) == expected and not set(rows) & set(union)
        union.update(rows)
        partitions.append(len(rows))
    assert set(union) == collected
    failed, old = failures(union), read(PRIOR / 'offline-failures.json')
    assert len(old) == 1356 and not set(failed) - set(old)
    resolved = {k:old[k] for k in sorted(set(old) - set(failed))}
    required = set(read(HERE / 'full-config.json')['required_resolved'])
    refinement = read(HERE / 'boundary-refinement.json')
    extra = set(refinement['cases'])
    assert required | extra == set(resolved) and len(extra) == 10 and len(resolved) == 138
    server = (ROOT / 'miniapp/server.py').read_text()
    lines = server.splitlines(True)
    for key,record in refinement['cases'].items():
        assert read(HERE / 'packet-plan.json')[key]['packet'] == 'T053-P11'
        assert sha(ROOT / record['test_source']) == record['test_source_sha256']
        caller = record['actual_caller']
        node = next(n for n in ast.parse(server).body if isinstance(n,ast.AsyncFunctionDef) and n.name==caller['function'])
        assert node.lineno == caller['line'] and hashlib.sha256(''.join(lines[node.lineno-1:node.end_lineno]).encode()).hexdigest() == caller['sha256']
    changes = {k:{'before':old[k], 'after':v} for k,v in failed.items() if stable(old[k]) != stable(v)}
    write('full-message-deltas.json', changes)
    assert not changes, ('Paired independent replay required for downstream reasons', len(changes))
    prior_ids = set(read(Path(read(PRIOR / 'full-inputs.json')['diagnostics']) / 'collection.json')['ids'])
    assert len(prior_ids) == 24388 and prior_ids <= collected
    new = collected - prior_ids
    assert len(new) == 184 and not new & set(failed)
    assert all(any(p in k for p in ['t053_p07_plisio_origins','t053_p08_aban_origins']) for k in new)
    chars = {k:v for k,v in union.items() if k.startswith('tests.characterization.')}
    factory = {k:v for k,v in union.items() if k.startswith('tests.contract.test_provider_factory_legacy::')}
    assert len(chars) == 588 and len(factory) == 53 and not failures(chars) and not failures(factory)
    plan = read(HERE / 'packet-plan.json')
    assert set(plan) == set(old)
    resolvedmap = {k:dict(plan[k], original_packet=plan[k]['packet'], packet=refinement['cases'][k]['packet'] if k in extra else plan[k]['packet'], batch4_disposition='resolved', before=old[k], resolution='Selected Plisio/Aban invoice refuses typed composite purchase, owned renewal target and its origin before callback payment/log/claim/fulfillment; Aban rechecks after provider await') for k in resolved}
    remainingplan = {k:dict(plan[k], batch4_disposition='remaining') for k in sorted(failed)}
    remaining = {k:['T053'] for k in sorted(failed)}
    import mutation_audit
    mutation_audit.main()
    mutation = read(HERE / 'mutation-review.json')
    summary = {'cases':len(union), 'passes':len(union)-len(failed), 'remaining_failures':len(failed), 'resolved_failures':len(resolved),
        'resolved_by_packet':dict(collections.Counter(v['packet'] for v in resolvedmap.values())), 'new_tests':len(new), 'new_failures':0,
        'reviewed_downstream_diagnostic_changes':len(changes), 'remaining_by_task':dict(collections.Counter('/'.join(v) for v in remaining.values())),
        'remaining_by_packet':dict(sorted(collections.Counter(plan[k]['packet'] for k in failed).items())), 'partitions':partitions,
        'ids_sha256':layout['ids_sha256'], 'characterization_passes':588, 'provider_factory_passes':53, 'errors':0, 'skips':0,
        'production_mutation_baseline_passes':mutation['baseline_passes'], 'valid_mutants_killed':mutation['valid_kills'], 'survivors':0, 'invalid_mutations':0,
        'prepacket_new_cases':184, 'prepacket_new_expected_failures':104, 'prepacket_new_controls':80, 'runtime_stable':True,
        'runtime_identity':inputs['runtime_identity_end'], 'scratch_cleaned':True, 'diagnostics':str(diagnostics), 'full_inputs_sha256':sha(HERE/'full-inputs.json'),
        'mutation_evidence_sha256':sha(HERE/'mutation-evidence.json'), 'all_prior_passing_cases_preserved':True}
    for name,value in [('offline-failures.json',failed),('resolved-failures.json',resolved),('remaining-task-map.json',remaining),
        ('resolved-task-map.json',resolvedmap),('remaining-packet-plan.json',remainingplan),('resolution-attribution.json',resolvedmap),('reconciled-offline-review.json',summary)]:
        write(name,value)
    write('saved-diagnostics.json',{'path':str(diagnostics),'files':{p.name:sha(p) for p in diagnostics.iterdir() if p.is_file()}})
    print(json.dumps(summary),flush=True)


if __name__ == '__main__':
    main()


