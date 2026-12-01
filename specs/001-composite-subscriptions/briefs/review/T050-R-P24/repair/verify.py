"""Approved barrier repair: original31cases, real lost-update and overload mutations."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as E
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[5]
STATE=Path('/home/nojan/.local/state/shopvpn-batch87-barrier-repair-20261201')
TEST='tests/integration/test_repository_transactions.py';SOURCE='composite/repository.py'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def once(s,a,b):assert s.count(a)==1,(a,s.count(a));return s.replace(a,b)
def main():
    native=(ROOT/SOURCE).read_text();noatomic=once(native,'connection.execute("BEGIN IMMEDIATE")','pass # mutation: no write transaction')
    noatomic=once(noatomic,'connection.execute("COMMIT")','pass # mutation: statements already autocommitted')
    noatomic=once(noatomic,'if not connection.in_transaction:','if False: # mutation: remove masking ownership check')
    variants=[('native',native,[TEST]),('non_atomic_lost_updates',noatomic,[TEST+'::test_two_writer_processes_lose_no_update']),('deferred_begin',once(native,'connection.execute("BEGIN IMMEDIATE")','connection.execute("BEGIN")'),[TEST+'::test_write_lock_is_taken_before_work_runs']),('silent_busy',once(native,'raise RepositoryBusy(self._busy_retries + 1) from exc','return None # mutation: suppress bounded overload'),[TEST+'::test_busy_overload_surfaces_as_a_typed_error_without_running_work'])]
    assert len({s for _,s,_ in variants})==4
    for _,s,_ in variants:ast.parse(s)
    assert sha(ROOT/TEST)=='5bb356a26b2469423101be685573151fd34cb1f1c498a4a803bbc445e056d613'
    old=(HERE/'test_repository_transactions.before.txt').read_text();new=(ROOT/TEST).read_text()
    asserts=lambda text:[ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(text)) if isinstance(n,ast.Assert)]
    assert asserts(old)==asserts(new)
    paths=['composite/__init__.py',SOURCE,'tests/__init__.py','tests/conftest.py','tests/integration/__init__.py',TEST,'tests/_harness/__init__.py','tests/_harness/network_guard.py','tests/_harness/multiprocess.py','tests/_harness/clock.py','tests/_harness/crash.py']
    pins={p:sha(ROOT/p) for p in paths};pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*') if p.is_file() and p.name in ['verify.py','capture.py','owner-authorization.json','test_repository_transactions.before.txt']})
    logs=STATE/'validation-v3';logs.mkdir(exist_ok=False)
    evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'freeze':subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True),'records':[],'assertion_ASTs_unchanged':True,'production_change':False,'R_family_primary_packet_credit':0}
    with tempfile.TemporaryDirectory(prefix='batch87-approved-barrier-') as directory:
        owned=Path(directory);source=owned/'source';source.mkdir();observer=owned/'observer';observer.mkdir();shutil.copyfile(HERE/'capture.py',observer/'repair_capture_observer.py');evidence['scratch']=str(owned)
        for p in paths:
            dest=source/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
        for name,text,selection in variants:
            (source/SOURCE).write_text(text);observation=logs/(name+'-observed.json');xml=logs/(name+'.xml');env=dict(os.environ,PYTHONPATH=os.pathsep.join([str(observer),str(source)]),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1',SHOPVPN_REPAIR_OBSERVATION=str(observation))
            cmd=[sys.executable,'-m','pytest',*selection,'--network=deny','-p','repair_capture_observer','-p','no:cacheprovider','-q','--tb=line',f'--basetemp={owned}/pytest-{name}',f'--junitxml={xml}']
            proc=subprocess.run(cmd,cwd=source,env=env,capture_output=True,text=True);log=logs/(name+'.log');log.write_text(proc.stdout+'\n'+proc.stderr)
            tree=E.parse(xml);cases=list(tree.iter('testcase'));assert not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
            failures={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None}
            if name=='native':assert proc.returncode==0 and len(cases)==31 and not failures,(proc.stdout,proc.stderr)
            else:
                assert proc.returncode==1 and len(cases)==1 and len(failures)==1,(name,proc.stdout,proc.stderr)
                message=next(iter(failures.values()))
                assertion_message=message.removeprefix('AssertionError: ')
                if name=='non_atomic_lost_updates':
                    actual=json.loads(observation.read_text());assert len(actual['children'])==2 and all(c['exit_code']==0 and c['error_type'] is None and len(c['reached'])==200 and c['value']==['wal',1,2,1000] for c in actual['children']),actual
                    assert 0<actual['counter']<200 and actual['effects']==200 and assertion_message.startswith('assert ') and '== 200' in message,(actual,message)
                elif name=='deferred_begin':assert assertion_message.startswith('assert (True, True) == (True, False)'),message
                else:assert 'DID NOT RAISE' in message and 'RepositoryBusy' in message,message
            evidence['records'].append({'name':name,'disposition':'passed_original31' if name=='native' else 'killed_behavior','command':cmd,'cwd':str(source),'generated_source_sha256':sha(source/SOURCE),'original_test_sha256':sha(source/TEST),'collected_ids':[c.get('classname')+'::'+c.get('name') for c in cases],'failures':failures,'log':str(log),'log_sha256':sha(log),'xml':str(xml),'xml_sha256':sha(xml),'observation':str(observation) if observation.exists() else None})
            (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n');print(name,evidence['records'][-1]['disposition'],flush=True)
        assert all(sha(ROOT/p)==v for p,v in pins.items())
    evidence['scratch_cleaned']=not owned.exists();(HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
