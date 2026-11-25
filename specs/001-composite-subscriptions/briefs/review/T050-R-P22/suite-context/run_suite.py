"""ONE authorized complete P22 execution, identical partitions, named-case observations."""
from pathlib import Path
import ast,contextlib,hashlib,importlib.util,json,os,shutil,subprocess,sys,tempfile,time,xml.etree.ElementTree as ET
ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn');HERE=Path(__file__).resolve().parent
REVIEW='specs/001-composite-subscriptions/briefs/review/T050-R-P22'
CANONICAL='tests.characterization.test_order_approval::test_web_returns_before_delivery_and_a_lost_task_is_never_resent'
CASE='tests/characterization/test_order_approval.py::test_web_returns_before_delivery_and_a_lost_task_is_never_resent'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
def reanchor():
    h=ROOT/REVIEW;e=json.loads((h/'evidence.json').read_text());run=json.loads((h/'accepted-campaign.json').read_text())['run_id'];assert run=='7ae10255635447959057f2db5ad5b014';d=Path('/home/nojan/.local/state/shopvpn-verification')/run;m=json.loads((d/'manifest.json').read_text());r=json.loads((d/'result.json').read_text());assert r['outcome']=='passed' and not r['source_changed'] and m['source']==r['source_after'];assert (d/'reviewed.json').exists();assert all(sha(ROOT/p)==v for p,v in e['inputs'].items());assert sha(Path(e['interpreter']).resolve())==e['interpreter_sha256'];assert subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True)==e['dependencies']
    v=module('reanchored_variants',h/'variants.py');base=[(ROOT/p).read_text() for p in v.SOURCES];generated={'production':base,**{n:texts for n,*texts in v.variants(*base)}};assert len(generated)==len(e['records'])==99
    for rec in e['records']:
        texts=generated[rec['name']]
        assert rec['generated_sources_sha256']=={p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(v.SOURCES,texts)}
        for text in texts:ast.parse(text)
        if rec['name']=='reference':assert texts!=base
        elif rec['name']!='production':assert texts!=generated['reference']
        log=Path(rec['logpath']);assert sha(log)==rec['log_sha256'];tree=ET.parse(log.with_suffix('.xml'));assert not list(tree.iter('error')) and not list(tree.iter('skipped'));cases=list(tree.iter('testcase'));ids=[c.get('classname')+'::'+c.get('name') for c in cases];assert ids==rec['collected_ids'] and len(ids)==len(set(ids));fail={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None};assert fail==dict(zip(rec['failed_ids'],rec['failure_messages']))
        if rec['name']=='reference':assert not fail and len(ids)==156
        elif rec['name']!='production':
            assert fail and all(s.startswith(('AssertionError:','assert ')) and 'assert 500' not in s for s in fail.values());expected=v.EXPECT[rec['name']];expected=expected if isinstance(expected,list) else [expected]
            for op,mode,reason in expected:assert any(f'test_selected_mutations[{op}-{mode}]' in k and reason in msg for k,msg in fail.items())
    (HERE/'targeted-reanchor.json').write_text(json.dumps({'campaign':run,'source_inputs_match':True,'dependencies_match':True,'generated_sources_reconstructed':99,'reference':156,'behavioral_kills':97,'no_test_execution_repeated':True,'not_double_credit':True},indent=2)+'\n')
def execute(scratch):
    import pytest
    full=module('original_full_suite',scratch/REVIEW/'full.py');output=HERE/'output';output.mkdir(exist_ok=True)
    with (output/'collection.log').open('w') as stream:
        with contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):code=pytest.main([*full.SUITES,'--network=deny','--collect-only','-q','-p','no:cacheprovider'],plugins=[full.Collection(output/'collection.json')])
    assert code==0;layout=json.loads((output/'collection.json').read_text());previous=json.loads((HERE/'original-collection.json').read_text());assert layout==previous and len(layout['ids'])==20782
    # Exact original membership and eight partition argument lists, not a retry
    # loop or isolated replacement. Only original partition4 loads observations.
    selected=[i for i,paths in enumerate(layout['partitions']) if 'tests/characterization/test_order_approval.py' in paths];assert selected==[4]
    procs=[];streams=[];commands=[]
    for i,paths in enumerate(layout['partitions']):
        argfile=output/f'part{i}.args';argfile.write_text('\n'.join(paths)+'\n')
        command=[sys.executable,'-m','pytest','@'+str(argfile),'--network=deny','-q','-p','no:warnings','-p','no:cacheprovider','--tb=no','--no-summary',f'--basetemp={scratch.parent}/pytest-state-{i}',f'--junitxml={output}/part{i}.xml']
        if i==4:command+=['-p','suite_observer']
        env=dict(os.environ,SHOPVPN_DIAGNOSTIC_TRACE=str(output/'observations.json'));commands.append(command);stream=(output/f'part{i}.log').open('w');streams.append(stream);procs.append(subprocess.Popen(command,cwd=scratch,env=env,stdout=stream,stderr=subprocess.STDOUT))
    codes=[p.wait() for p in procs]
    for stream in streams:stream.close()
    (output/'execution.json').write_text(json.dumps({'commands':commands,'exit_codes':codes,'same_eight_partitions':True,'observed_partition':4,'no_second_execution':True},indent=2)+'\n');assert all(c in (0,1) for c in codes),codes
    cases=[]
    for i in range(8):
        tree=ET.parse(output/f'part{i}.xml');assert not list(tree.iter('error')) and not list(tree.iter('skipped'));cases+=list(tree.iter('testcase'))
    ids=[c.get('classname')+'::'+c.get('name') for c in cases];assert len(ids)==len(set(ids)) and sorted(ids)==layout['ids'];fail={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None};(output/'observed-failures.json').write_text(json.dumps(fail,indent=2)+'\n')
    config=json.loads((scratch/REVIEW/'full-config.json').read_text());old=json.loads((scratch/config['baseline']).read_text());new=json.loads((scratch/REVIEW/'expected_failures.json').read_text());assert len(old)==4868 and len(new)==5 and not set(old)&set(new);expected={**old,**new};assert len(expected)==4873;assert set(fail)==set(expected),{'unexpected':sorted(set(fail)-set(expected)),'lost':sorted(set(expected)-set(fail))};assert all(full.stable(fail[k])==full.stable(s) for k,s in expected.items())
    char=[c for c in cases if c.get('classname').startswith('tests.characterization.')];factory=[c for c in cases if c.get('classname')=='tests.contract.test_provider_factory_legacy'];assert len(char)==588 and len(factory)==53 and all(c.find('failure') is None for c in char+factory)
    named=[c for c in cases if c.get('classname')+'::'+c.get('name')==CANONICAL];assert len(named)==1 and named[0].find('failure') is None
    observer=json.loads((output/'observations.json').read_text());assert observer['dropped_events']==0;assert [p['phase'] for p in observer['phases']]==['setup','call','teardown'];assert all(p['nodeid']==CASE for p in observer['phases']);assert (output/'named-case-thread-stacks.log').exists()
    summary={'cases':len(cases),'passes':len(cases)-len(fail),'declared_failures':len(fail),'inherited_failures':len(old),'new_failures':len(new),'characterization_passes':len(char),'provider_factory_passes':len(factory),'ids_sha256':layout['ids_sha256'],'same_original_partitions':True,'unchanged_canonicalizer_sha256':sha(scratch/REVIEW/'full.py'),'errors':0,'skips':0,'unexpected':[],'lost':[],'canonical_reason_changes':{},'named_case_seconds':named[0].get('time'),'raw_firstline_variations':{k:[s.splitlines()[0],fail[k].splitlines()[0]] for k,s in old.items() if s.splitlines()[0]!=fail[k].splitlines()[0]},'diagnostic_hashes':{p.name:sha(p) for p in output.iterdir() if p.is_file()},'original_timeout_cause':'still unestablished;passing current run does not prove a fix'};(output/'acceptance-review.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary),flush=True)
def main():
    entry=json.loads((HERE/'entry-preservation.json').read_text());assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()==entry['head']=='3442eebf06da7990d6c8d61a3b76e1fba4b61c4f';assert all(sha(ROOT/p)==s for p,s in entry['tracked'].items());assert all(sha(ROOT/p)==s for p,s in entry['untracked'].items());reanchor()
    original=Path('/home/nojan/.local/state/batch86-R-P22-offline-evidence-vywhtenr/collection.json');assert sha(original)==sha(HERE/'original-collection.json')
    config=json.loads((ROOT/REVIEW/'full-config.json').read_text());paths=[p for p in entry['tracked'] if Path(p).suffix=='.py' and (len(Path(p).parts)==1 or Path(p).parts[0] in {'tests','composite','panel_providers','admin_panel','miniapp'})]+config['extra_files']+config['support_files']+[REVIEW+'/'+n for n in ['full.py','full-config.json','expected_failures.json']];pins={p:sha(ROOT/p) for p in sorted(set(paths))};freeze=subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True);(HERE/'pip-freeze.txt').write_text(freeze)
    record={'head':entry['head'],'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'freeze_sha256':sha(HERE/'pip-freeze.txt'),'observer_sha256':sha(HERE/'suite_observer.py'),'runner_sha256':sha(Path(__file__)),'original_collection_sha256':sha(original),'original_internal_timeout_seconds':5,'named_case_stack_dump_seconds':3,'no_source_semantics_changes':True,'environment_overrides':{'PYTHONDONTWRITEBYTECODE':'1','PYTHON_DOTENV_DISABLED':'1','PYTHONPATH':'unique scratch/source'}}
    with tempfile.TemporaryDirectory(prefix='batch86-suite-context-once-') as directory:
        owned=Path(directory);scratch=owned/'source';scratch.mkdir()
        for rel in pins:
            target=scratch/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,target);assert sha(target)==pins[rel]
        for rel in ['miniapp/static','admin_panel/static']:(scratch/rel).mkdir(parents=True,exist_ok=True)
        shutil.copyfile(HERE/'suite_observer.py',scratch/'suite_observer.py');env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1');command=[sys.executable,str(Path(__file__)),'_execute',str(scratch)];record.update(scratch=str(owned),cwd=str(scratch),command=command);(HERE/'inputs.json').write_text(json.dumps(record,indent=2)+'\n')
        with (HERE/'one-execution-started.json').open('x') as stream:json.dump({'command':command,'cwd':str(scratch),'unix_time':time.time(),'same_eight_partitions':True},stream,indent=2)
        proc=subprocess.run(command,cwd=scratch,env=env);record['exit_code']=proc.returncode;assert all(sha(ROOT/p)==s for p,s in entry['tracked'].items());assert all(sha(ROOT/p)==s for p,s in entry['untracked'].items());assert all(sha(scratch/p)==s for p,s in pins.items())
    record['scratch_cleaned']=not owned.exists();(HERE/'inputs.json').write_text(json.dumps(record,indent=2)+'\n');raise SystemExit(proc.returncode)
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='_execute':execute(Path(sys.argv[2]))
    else:main()
