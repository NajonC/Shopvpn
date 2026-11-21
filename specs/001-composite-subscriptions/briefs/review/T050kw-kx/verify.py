"""Owned source-only offline campaign; exact assertion and source identity checks."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
PACKET=['tests/integration/test_composite_admin_initial_supply.py']
DEPENDENCIES=['tests/integration/test_composite_no_bot_fulfillment.py']
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    baseline=[(ROOT/p).read_text() for p in SOURCES]
    campaigns=list(variants(*baseline))
    assert len({v[0] for v in campaigns})==len(campaigns)
    for name,*texts in campaigns:
        for s in texts:ast.parse(s)
        if name!='reference':assert texts!=campaigns[0][1:]
    if '--preflight' in sys.argv:print('valid transformations',len(campaigns));return
    paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+PACKET+DEPENDENCIES
    pins={p:sha(ROOT/p) for p in set(paths) if p and (ROOT/p).is_file() and Path(p).suffix=='.py'}
    pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
    deps=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True)
    evidence={'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':deps,'records':[]}
    with tempfile.TemporaryDirectory(prefix='batch70-P01-reference-') as directory:
        scratch=Path(directory);evidence['scratch']=str(scratch)
        for rel in paths:
            p=Path(rel)
            if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
            target=scratch/p;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,target)
        for p in ('miniapp/static','admin_panel/static'):(scratch/p).mkdir(parents=True,exist_ok=True)
        env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1')
        for name,*texts in campaigns:
            for path,s in zip(SOURCES,texts):(scratch/path).write_text(s)
            selection=[] if name=='reference' else ['-k', 'test_patch_supply' if name.startswith('C01') else 'test_initial_supply']
            xml=scratch/'result.xml'
            command=[sys.executable,'-m','pytest',*(PACKET+DEPENDENCIES if name=='reference' else PACKET),*selection,'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={scratch}/pytest-state',f'--junitxml={xml}']
            proc=subprocess.run(command,cwd=scratch,env=env,capture_output=True,text=True,timeout=120)
            tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
            assert cases and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
            messages=[c.find('failure').get('message','') for c in failed]
            if name=='reference':assert proc.returncode==0 and not failed,(name,proc.stdout,proc.stderr)
            else:
                assert proc.returncode==1 and failed,(name,proc.stdout,proc.stderr)
                assert all(m.startswith(('AssertionError:','assert ')) and '500' not in m for m in messages),(name,proc.stdout)
                expected=('composite PATCH reached' if name.startswith('C01') and name.endswith(('_omit','_late','_primary_only')) else
                          'composite initial supply reached' if name.startswith('C02') and name.endswith(('_omit','_late','_primary_only')) else
                          'PATCH credit/log must persist before audit' if name=='C01_audit_before_credit' else
                          'initial request must persist before audit' if name=='C02_audit_before_request' else
                          'initial notification must observe persisted requester FSM' if name=='C02_notice_before_fsm' else None)
                if expected:assert any(expected in m for m in messages),(name,expected,messages)
            evidence['records'].append({'name':name,'disposition':'passed' if name=='reference' else 'killed','command':command,'cwd':str(scratch),'generated_source_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'cases':len(cases),'failed_ids':[c.get('classname')+'::'+c.get('name') for c in failed],'failure_messages':messages,'log_sha256':hashlib.sha256(proc.stdout.encode()).hexdigest()})
            (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
            print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
        assert all(sha(ROOT/p)==v for p,v in pins.items())
    evidence['scratch_cleaned']=not scratch.exists()
    (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
