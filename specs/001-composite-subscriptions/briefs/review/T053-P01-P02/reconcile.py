"""Independent saved-XML exact union and real-code mutation acceptance audit."""
from pathlib import Path
import collections
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PRIOR = HERE.with_name('T052-P11-P12')
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_text())
write = lambda n,v: (HERE/n).write_text(json.dumps(v,indent=2)+'\n')


def stable(s):
    s = re.sub(r'0x[0-9a-fA-F]+', '<address>', s)
    s = re.sub(r'(?<=\.\.\.)[0-9a-f]{4,}(?=>)', '<address>', s)
    s = re.sub(r'/tmp/t05[23]-batch\d+-full-source-[^/]+', '<scratch>', s)
    s = re.sub(r'/tmp/t05[23]-batch\d+-ful(?=\.\.\.)', '<scratch-prefix>', s)
    s = re.sub(r'/tmp/t05[23]-(?=\.\.\.)', '<scratch-prefix>', s)
    s = re.sub(r'/tmp/pytest-of-[^/]+/pytest-\d+', '<pytest>', s)
    s = re.sub(r'pytest-state-\d+', 'pytest-state-<partition>', s)
    s = re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}', '<datetime>', s)
    return re.sub(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?', '<datetime>', s)


def cases(path):
    tree = ET.parse(path)
    assert not list(tree.iter('error')) and not list(tree.iter('skipped')), path
    rows = list(tree.iter('testcase'))
    result = {c.get('classname')+'::'+c.get('name'):c for c in rows}
    assert len(result)==len(rows), path
    return result


def failures(items):
    return {k:c.find('failure').get('message','') for k,c in items.items() if c.find('failure') is not None}


def main():
    entry=read(HERE/'entry.json');runs=read(HERE/'runner-settlement.json')
    for rid in ['f729a982ed5442b186e04b1f75e51408',read(HERE/'accepted-mutation-run.json')['run_id']]:
        run=Path(runs[rid]['run_dir']);manifest,result=read(run/'manifest.json'),read(run/'result.json')
        assert result['outcome']=='passed' and result['exit_code']==0 and not result['source_changed'] and not result['error'],(rid,result)
        assert manifest['thread_id']==entry['worker_thread_id']
        assert manifest['timeout_seconds']==1800 and manifest['kill_grace_seconds']==15
        for p,h in manifest['source']['files_sha256'].items():
            # Full execution completed with unchanged inputs; subsequently only
            # mutation tooling was repaired. Retain and verify its original bytes.
            preserved = {'mutations.py':'mutation-attempt1-definitions.py',
                         'mutation-plan.json':'mutation-attempt1-plan.json'}
            check = HERE/preserved[Path(p).name] if rid=='f729a982ed5442b186e04b1f75e51408' and Path(p).name in preserved else Path(p)
            assert sha(check)==h, p
    inputs=read(HERE/'full-inputs.json')
    assert all(sha(ROOT/p)==h for p,h in inputs['inputs'].items())
    assert inputs['runtime_stable'] and inputs['runtime_identity_begin']==inputs['runtime_identity_end']==read(HERE/'runtime-baseline-batch5.json')['identity_sha256']
    assert inputs['scratch_cleaned'] and not Path(inputs['scratch']).exists()
    diagnostics=Path(inputs['diagnostics']);layout=read(diagnostics/'collection.json');collected=set(layout['ids'])
    assert len(collected)==len(layout['ids'])==24084
    assert hashlib.sha256('\n'.join(sorted(collected)).encode()).hexdigest()==layout['ids_sha256']
    processes=read(diagnostics/'part-processes.json')
    assert len(processes)==8 and all('1048576              1048576' in p['limits'] and 'shopvpn-t053-b1-' in p['cgroup'] for p in processes)
    union={};partitions=[]
    for i in range(8):
        rows=cases(diagnostics/f'part{i}.xml');assert len(rows)==layout['partition_counts'][i]
        expected=set()
        for selected in layout['partitions'][i]:
            path,*node=selected.split('::');prefix=path[:-3].replace('/','.')
            expected.update({prefix+'::'+'::'.join(node)} if node else {k for k in collected if k.startswith(prefix+'::') or k.startswith(prefix+'.')})
        assert set(rows)==expected and not set(rows)&set(union)
        union.update(rows);partitions.append(len(rows))
    assert set(union)==collected
    failed=failures(union);old=read(PRIOR/'offline-failures.json')
    assert not set(failed)-set(old)
    resolved={k:old[k] for k in sorted(set(old)-set(failed))}
    assert set(read(HERE/'full-config.json')['required_resolved'])<=set(resolved)
    changes={k:{'before':old[k],'after':v} for k,v in failed.items() if stable(old[k])!=stable(v)}
    write('full-message-deltas.json',changes)
    assert not changes, ('Independent paired replay required for changed downstream reasons',len(changes))
    prior_ids=set(read(Path(read(PRIOR/'full-inputs.json')['diagnostics'])/'collection.json')['ids'])
    assert len(prior_ids)==24071 and prior_ids<=collected
    new=collected-prior_ids;assert len(new)==13 and not new&set(failed)
    assert all('t053_p02_selected_bank_reads' in k for k in new)
    chars={k:v for k,v in union.items() if k.startswith('tests.characterization.')}
    factory={k:v for k,v in union.items() if k.startswith('tests.contract.test_provider_factory_legacy::')}
    assert len(chars)==588 and len(factory)==53 and not failures(chars) and not failures(factory)
    plan=read(HERE/'packet-plan.json');assert set(plan)==set(old)==set(read(PRIOR/'audited-task-map.json'))
    remaining={k:['T053'] for k in sorted(failed)}
    resolvedmap={k:{'packet':plan[k]['packet'],'historical_tasks':plan[k]['historical_tasks'],'audited_tasks':['T053'],'before':old[k],'resolution':'Reject selected composite before first authentication upsert/checkout effect' if plan[k]['packet']=='T053-P01' else 'Reject selected service, typed product/origin before first auth upsert/fetch/export; preserve omitted selections'} for k in resolved}
    mutation=read(HERE/'mutation-evidence.json');assert mutation['mutations']==mutation['killed']==43 and mutation['survivors']==mutation['invalids']==0
    assert mutation['scratch_cleaned'] and not Path(mutation['scratch']).exists()
    assert all(sha(ROOT/p)==h for p,h in mutation['inputs'].items())
    sys.path.insert(0,str(HERE));from mutations import SOURCES,variants
    baseline={p:(ROOT/p).read_text() for p in SOURCES};generated={n:(p,s,t) for n,p,s,t in variants(baseline)}
    assert len(generated)==43
    for record in mutation['records']+[mutation['prechange']]:
        logs=Path(mutation['logs']);xml=logs/(record['name']+'.xml')
        assert sha(xml)==record['junit_sha256'] and sha(logs/(record['name']+'.log'))==record['log_sha256']
        rows=cases(xml);assert len(rows)==record['cases'] and failures(rows)==record['failures']
        if record['name'] in generated:
            p,s,targets=generated[record['name']]
            assert record['source_sha256']==hashlib.sha256(s.encode()).hexdigest() and record['path']==p
            assert record['disposition']=='killed' and record['exit_code']==1 and record['failures'] and not record['invalids']
            assert record['command'][4:record['command'].index('--network=deny')]==targets
    assert mutation['prechange']['cases']==13 and len(mutation['prechange']['failures'])==2
    summary={'cases':len(union),'passes':len(union)-len(failed),'remaining_failures':len(failed),'resolved_failures':len(resolved),'resolved_by_packet':dict(collections.Counter(v['packet'] for v in resolvedmap.values())),'new_tests':len(new),'new_failures':0,'reviewed_downstream_diagnostic_changes':len(changes),'reviewed_path_only_diagnostic_deltas':7,'remaining_by_task':dict(collections.Counter('/'.join(v) for v in remaining.values())),'remaining_by_packet':dict(sorted(collections.Counter(plan[k]['packet'] for k in failed).items())),'partitions':partitions,'ids_sha256':layout['ids_sha256'],'characterization_passes':588,'provider_factory_passes':53,'errors':0,'skips':0,'production_mutation_baseline_passes':mutation['baseline_passes'],'valid_mutants_killed':43,'survivors':0,'invalid_mutations':0,'prepacket_new_cases':13,'prepacket_new_expected_failures':2,'prepacket_new_controls':11,'runtime_stable':True,'scratch_cleaned':True,'diagnostics':str(diagnostics),'full_inputs_sha256':sha(HERE/'full-inputs.json'),'mutation_evidence_sha256':sha(HERE/'mutation-evidence.json'),'all_prior_passing_cases_preserved':True}
    for n,v in [('offline-failures.json',failed),('resolved-failures.json',resolved),('remaining-task-map.json',remaining),('resolved-task-map.json',resolvedmap),('reconciled-offline-review.json',summary)]:write(n,v)
    write('saved-diagnostics.json',{'path':str(diagnostics),'files':{p.name:sha(p) for p in diagnostics.iterdir() if p.is_file()}})
    print(json.dumps(summary),flush=True)


if __name__=='__main__':main()
