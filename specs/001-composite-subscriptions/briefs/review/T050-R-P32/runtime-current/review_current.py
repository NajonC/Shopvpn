"""Independent current-runtime evidence review, original membership/assertion comparison."""
from pathlib import Path
import hashlib,importlib.util,json,re,sys,xml.etree.ElementTree as ET
from runtime_identity import observe
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(__file__).resolve().parent;BASE=Path('/home/nojan/.local/state/shopvpn-batch91-runtime-20261203')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_text())
def stable(s):
    s=re.sub(r'0x[0-9a-fA-F]+','<address>',s.splitlines()[0]);return re.sub(r'(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}','<datetime>',s)
def main():
    packet,kind,run=sys.argv[1:];h=HERE/packet/kind;orig=HERE.parent.parent/('T050-R-'+packet);d=Path.home()/'.local/state/shopvpn-verification'/run
    m=read(d/'manifest.json');r=read(d/'result.json');assert r['outcome']=='passed' and r['exit_code']==0 and not r['source_changed'] and m['source']==r['source_after'];assert m['thread_id']=='mcp:launch:925df0fd5c959de18b95370a6002dd6b8e8c1b1874401d5652e2d039069744f7';assert m['timeout_seconds']==1800 and m['kill_grace_seconds']==15
    for p,value in m['source']['files_sha256'].items():assert sha(ROOT/p)==value
    x=read(h/'execution.json');assert x['runtime_stable'] and x['snapshot_cleaned'] and not Path(x['snapshot']).exists() and x['exact_original_inputs_verified'];assert x['driver_sha256']==sha(HERE/'snapshot_runner.py') and x['identity_tool_sha256']==sha(HERE/'runtime_identity.py')
    baseline=read(BASE/'runtime-baseline.json');begin=read(h/'runtime-begin.json');end=read(h/'runtime-end.json');now=observe();assert begin['identity']==end['identity']==baseline['identity']==now['identity'];(h/'runtime-review.json').write_text(json.dumps(now,indent=2)+'\n')
    for rel,value in x['original_inputs'].items():assert sha(ROOT/rel)==value
    report={'run_id':run,'original_run_id':x['original_run_id'],'exact_original_snapshot_inputs':True,'source_changed':False,'runtime_stable':True,'runtime_identity_sha256':now['identity_sha256'],'runtime_begin_end_current_equal':True,'snapshot_cleaned':True,'new_unique_credit':0,'runner_manifest_sha256':sha(d/'manifest.json'),'runner_result_sha256':sha(d/'result.json'),'runner_log_sha256':sha(d/'check.log')}
    if kind=='campaign':
        old=read(orig/'evidence.json');e=read(h/'evidence.json');assert e['inputs']==old['inputs'] and e['interpreter_sha256']==baseline['identity']['interpreter_sha256'] and e['dependencies']==baseline['identity']['dependency_freeze'];assert e['scratch_cleaned'] and not Path(e['scratch']).exists()
        spec=importlib.util.spec_from_file_location('original_variants_review',orig/'variants.py');v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v);inputs=[(ROOT/p).read_text() for p in v.SOURCES];generated={'production':inputs,**{n:s for n,*s in v.variants(*inputs)}};assert len(e['records'])==len(old['records'])==len(generated);checks=[]
        for rec,previous in zip(e['records'],old['records']):
            for key in ('name','disposition','generated_sources_sha256','test_sha256','collected_ids','failed_ids'):assert rec[key]==previous[key],(rec['name'],key)
            assert [stable(m) for m in rec['failure_messages']]==[stable(m) for m in previous['failure_messages']]
            for p,text in zip(v.SOURCES,generated[rec['name']]):assert (Path(e['logs'])/rec['name']/Path(p).name).read_text()==text and hashlib.sha256(text.encode()).hexdigest()==rec['generated_sources_sha256'][p]
            log=Path(rec['logpath']);assert sha(log)==rec['log_sha256'];tree=ET.parse(log.with_suffix('.xml'));assert not list(tree.iter('error')) and not list(tree.iter('skipped'));cases=list(tree.iter('testcase'));ids=[c.get('classname')+'::'+c.get('name') for c in cases];fail={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None};assert ids==rec['collected_ids'] and fail==dict(zip(rec['failed_ids'],rec['failure_messages']))
            if rec['name'] in v.EXPECT:
                for entry,mode,reason in v.EXPECT[rec['name']]:
                    case=f'test_selected_extra_poll[{mode}]' if packet=='P31' else f'test_selected_extra_admin[{entry}-{mode}]';matches=[i for i,msg in fail.items() if case in i and reason in msg];assert matches,(rec['name'],reason);checks.append({'mutation':rec['name'],'required_assertion':reason,'intended_failed_ids':matches})
        assert len(checks)==(24 if packet=='P31' else 78);report.update(production_passes=len(e['records'][0]['collected_ids'])-len(e['records'][0]['failed_ids']),declared_missing=len(e['records'][0]['failed_ids']),reference_case_executions=len(e['records'][1]['collected_ids']),valid_mutation_execution_count=len(checks),mutation_assertions=checks,exact_old_generated_variants_and_case_failure_membership=True)
    else:
        old=read(orig/'full-inputs.json');a=read(h/'full-inputs.json');o=Path(a['diagnostics']);review=read(o/'offline-review.json');layout=read(o/'collection.json');oldlayout=read(Path(old['diagnostics'])/'collection.json');assert a['inputs']==old['inputs'] and a['interpreter_sha256']==baseline['identity']['interpreter_sha256'] and a['dependencies']==baseline['identity']['dependency_freeze'] and a['scratch_cleaned'] and not Path(a['scratch']).exists();assert layout==oldlayout
        for p,value in review['diagnostic_hashes'].items():assert sha(o/p)==value
        ids=set(layout['ids']);union=set();cases=[];parts=[]
        for i,selectors in enumerate(layout['partitions']):
            tree=ET.parse(o/f'part{i}.xml');assert not list(tree.iter('error')) and not list(tree.iter('skipped'));current=list(tree.iter('testcase'));actual={c.get('classname')+'::'+c.get('name') for c in current};expected=set()
            for selector in selectors:
                fields=selector.split('::');stem=fields[0][:-3].replace('/','.')
                if len(fields)==1:expected|={x for x in ids if x.startswith(stem+'::') or x.startswith(stem+'.')}
                else:expected.add(stem+('.'+'.'.join(fields[1:-1]) if len(fields)>2 else '')+'::'+fields[-1])
            assert actual==expected and not actual&union;union|=actual;cases+=current;parts.append({'partition':i,'cases':len(actual),'ids_sha256':hashlib.sha256('\n'.join(sorted(actual)).encode()).hexdigest(),'selectors_exact':True})
        assert union==ids and len(cases)==len(ids);fail={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None};oldfail=read(orig/'offline-failures.json');assert set(fail)==set(oldfail) and all(stable(fail[k])==stable(v) for k,v in oldfail.items())
        config=read(orig/'full-config.json');inherited=read(ROOT/config['baseline']);new=read(orig/'expected_failures.json');assert not set(inherited)&set(new) and set(fail)==set(inherited)|set(new);assert all(stable(fail[k])==stable(v) for k,v in {**inherited,**new}.items())
        char=[c for c in cases if c.get('classname').startswith('tests.characterization.')];factory=[c for c in cases if c.get('classname')=='tests.contract.test_provider_factory_legacy'];assert len(char)==588 and len(factory)==53 and all(c.find('failure') is None for c in char+factory)
        processes=read(o/'part-processes.json');assert len(processes)==8 and all('1048576              1048576' in p['limits'] and f'shopvpn-batch91-current-{packet.lower()}-full.service' in p['cgroup'] and 't3code-codex-' not in p['cgroup'] for p in processes)
        fields=('cases','passes','declared_failures','inherited_failures','new_failures','ids_sha256','characterization_passes','provider_factory_passes','errors','skips','stable_reason_mismatches');oldreview=read(orig/'offline-review.json');assert {k:review[k] for k in fields}=={k:oldreview[k] for k in fields};report.update(result={k:review[k] for k in fields},all8exact_disjoint_partitions=parts,exact_old_collection_partition_layout_and_failures=True,actual_pytest_nofile=[1048576,1048576],actual_pytest_cgroups_outside_codex=True,unexpected=[],lost=[],changed_canonical_reasons={})
    (h/'review.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k not in ('mutation_assertions','all8exact_disjoint_partitions')},indent=2))
if __name__=='__main__':main()
