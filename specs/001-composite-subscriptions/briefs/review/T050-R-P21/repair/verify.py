"""Owner-approved T015 helper exception: exact hashes, real SQL schedule and mutants."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[5];TEST='tests/characterization/test_order_approval.py';PROBE='tests/_review_t015_probe.py'
CASES=[TEST+'::'+x for x in ['test_concurrent_approvals_settle_once','test_web_concurrent_approvals_settle_once','test_telegram_and_web_approvals_settle_once']]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def edit(source,name,old,new):
    nodes=[n for n in ast.walk(ast.parse(source)) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name];assert len(nodes)==1;n=nodes[0];lines=source.splitlines(True);body=''.join(lines[n.lineno-1:n.end_lineno]);assert body.count(old)==1
    return ''.join(lines[:n.lineno-1])+body.replace(old,new)+''.join(lines[n.end_lineno:])
def main():
    before=(HERE/'test_order_approval.before.txt').read_text();after=(ROOT/TEST).read_text();assert hashlib.sha256(before.encode()).hexdigest()=='ddb22753d2afafdb991db3e1f21106719485313645983e1da982afac4f7a1f13';assert sha(ROOT/TEST)=='9d9c8616487535b60528642b4b2fb64d6e269046aab80bd95343fa4322ac15ec'
    def without_helper(s):
        tree=ast.parse(s);tree.body=[n for n in tree.body if not isinstance(n,ast.FunctionDef) or n.name!='hold_first_two'];return ast.dump(tree,include_attributes=False)
    assert without_helper(before)==without_helper(after)
    assertions=lambda s:[ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(s)) if isinstance(n,ast.Assert)]
    assert assertions(before)==assertions(after)
    db=(ROOT/'database.py').read_text();variants=[('baseline',after,db,[PROBE,*CASES],None),('restore_old_helper',before,db,[PROBE],'each actual SQL read precedes its barrier entry'),('remove_barrier',edit(after,'hold_first_two','            barrier.wait()','            pass'),db,[PROBE],'exactly two actual reads, barrier entries and claim attempts'),('duplicate_read',edit(after,'hold_first_two','        result = real(*args, **kwargs)','        result = real(*args, **kwargs)\n        real(*args, **kwargs)'),db,[PROBE],'exactly two actual reads, barrier entries and claim attempts'),('remove_atomic_claim_predicate',after,edit(db,'claim_order',"WHERE id=? AND status='pending'","WHERE id=?"),CASES,None),('claim_without_persistence',after,edit(db,'claim_order','            return cur.rowcount > 0','            conn.rollback()\n            return True'),CASES,None)]
    # No syntax/no-op fault can count as a behavioral kill.
    for name,t,d,tests,reason in variants:ast.parse(t);ast.parse(d)
    logs=Path(tempfile.mkdtemp(prefix='batch86-T015-repair-',dir=Path.home()/'.local/state'));results=[]
    paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0');pins={p:sha(ROOT/p) for p in paths if p and Path(p).suffix=='.py'};pins[str(HERE.relative_to(ROOT)/'schedule_probe.py')]=sha(HERE/'schedule_probe.py');pins[str(HERE.relative_to(ROOT)/'verify.py')]=sha(HERE/'verify.py')
    with tempfile.TemporaryDirectory(prefix='batch86-T015-source-') as directory:
        owned=Path(directory);scratch=owned/'source';scratch.mkdir()
        for p in paths:
            if not p or Path(p).suffix!='.py' or (len(Path(p).parts)>1 and Path(p).parts[0] not in ['tests','composite','panel_providers','admin_panel','miniapp']):continue
            dest=scratch/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
        shutil.copyfile(HERE/'schedule_probe.py',scratch/PROBE)
        for p in ['miniapp/static','admin_panel/static']:(scratch/p).mkdir(parents=True,exist_ok=True)
        for name,t,d,tests,reason in variants:
            (scratch/TEST).write_text(t);(scratch/'database.py').write_text(d);trace=logs/(name+'-trace.json')
            env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1',T015_TRACE_FILE=str(trace));cmd=[sys.executable,'-m','pytest',*tests,'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={logs}/{name}.xml'];p=subprocess.run(cmd,cwd=scratch,env=env,capture_output=True,text=True,timeout=180);log=logs/(name+'.log');log.write_text(p.stdout+'\n'+p.stderr);tree=ET.parse(log.with_suffix('.xml'));cases=list(tree.iter('testcase'));failed={c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in cases if c.find('failure') is not None};assert len(cases)==(4 if name=='baseline' else 1 if tests==[PROBE] else 3) and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,p.stdout,p.stderr)
            if name=='baseline':assert p.returncode==0 and not failed,(name,p.stdout,p.stderr)
            else:
                assert p.returncode==1 and failed and all(x.startswith(('AssertionError:','assert ')) and 'assert 500' not in x for x in failed.values()),(name,p.stdout,p.stderr)
                if reason:assert any(reason in x for x in failed.values()),(name,failed)
                else:assert len(failed)==3,(name,failed)
            results.append({'name':name,'disposition':'pass' if name=='baseline' else 'killed','command':cmd,'cases':[c.get('classname')+'::'+c.get('name') for c in cases],'failures':failed,'generated_hashes':{TEST:hashlib.sha256(t.encode()).hexdigest(),'database.py':hashlib.sha256(d.encode()).hexdigest()},'logpath':str(log),'log_sha256':sha(log),'trace':str(trace) if trace.exists() else None});print('T015',name,results[-1]['disposition'],flush=True)
        assert all(sha(ROOT/p)==v for p,v in pins.items())
    (HERE/'evidence.json').write_text(json.dumps({'before_sha256':hashlib.sha256(before.encode()).hexdigest(),'after_sha256':sha(ROOT/TEST),'every_assertion_unchanged':True,'all_other_AST_unchanged':True,'assertion_count':len(assertions(after)),'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'logs':str(logs),'scratch':str(owned),'scratch_cleaned':not owned.exists(),'records':results,'auxiliary_not_R_family':True},indent=2)+'\n')
if __name__=='__main__':main()
