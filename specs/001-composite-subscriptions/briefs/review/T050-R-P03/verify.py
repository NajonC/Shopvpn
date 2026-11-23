"""Owned source-only offline campaign; exact assertion and source identity checks."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
PACKET=['tests/integration/test_composite_invoice_entry_effects.py']
DEPENDENCIES=[]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    oracles=json.loads((HERE/'mutation-oracles.json').read_text())
    baseline=[(ROOT/p).read_text() for p in SOURCES]
    campaigns=list(variants(*baseline))
    assert len({v[0] for v in campaigns})==len(campaigns)
    for name,*texts in campaigns:
        for s in texts:ast.parse(s)
        if name!='reference':assert texts!=campaigns[0][1:]
    test=(ROOT/PACKET[0]).read_text()
    assert test.count("\n  if marker=='native':\n   assert isinstance(row,sqlite3.Row)")==1
    assert test.count('      native_getters.append((_name,self,row))')==1
    if '--preflight' in sys.argv:print('valid transformations',len(campaigns));return
    for label in ['seed','ipn_order','ipn_product']:campaigns.append(('fixture_substitution_'+label,*campaigns[0][1:]))
    paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+PACKET+DEPENDENCIES
    pins={p:sha(ROOT/p) for p in set(paths) if p and (ROOT/p).is_file() and Path(p).suffix=='.py'}
    pins.update({str(p.relative_to(ROOT)):sha(p) for p in HERE.glob('*.py')})
    deps=subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True)
    logs=Path(tempfile.mkdtemp(prefix='batch77-P03-logs-',dir=Path.home()/'.local/state'))
    evidence={'logs':str(logs),'inputs':pins,'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':deps,'records':[]}
    with tempfile.TemporaryDirectory(prefix='batch77-R-P03-reference-') as directory:
        owned=Path(directory);scratch=owned/'source';scratch.mkdir();evidence['scratch']=str(owned)
        for rel in paths:
            p=Path(rel)
            if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
            target=scratch/p;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,target)
        for p in ('miniapp/static','admin_panel/static'):(scratch/p).mkdir(parents=True,exist_ok=True)
        env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1')
        for name,*texts in [('production',*baseline)]+campaigns:
            for path,s in zip(SOURCES,texts):(scratch/path).write_text(s)
            for rel in PACKET:(scratch/rel).write_bytes((ROOT/rel).read_bytes())
            if name.startswith('fixture_substitution_'):
                label=name.removeprefix('fixture_substitution_')
                tp=scratch/PACKET[0];text=tp.read_text()
                if label=='seed':
                    anchor="\n  if marker=='native':\n   assert isinstance(row,sqlite3.Row)"
                    assert text.count(anchor)==1
                    text=text.replace(anchor,"\n  if marker=='native':\n   row=dict(row)\n   assert isinstance(row,sqlite3.Row)")
                else:
                    anchor="      native_getters.append((_name,self,row))"
                    assert text.count(anchor)==1
                    text=text.replace(anchor,"      if _name=="+repr('get_'+label.removeprefix('ipn_'))+":row=dict(row)\n"+anchor)
                tp.write_text(text)
            selection=[]
            xml=scratch/'result.xml'
            command=[sys.executable,'-m','pytest',*(PACKET+DEPENDENCIES if name=='reference' else PACKET),*selection,'--network=deny','-q','--tb=line','-p','no:cacheprovider',f'--basetemp={owned}/pytest-state',f'--junitxml={xml}']
            proc=subprocess.run(command,cwd=scratch,env=env,capture_output=True,text=True,timeout=120)
            (logs/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
            tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
            assert len(cases)==14 and len({c.get('classname')+'::'+c.get('name') for c in cases})==14
            assert cases and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
            messages=[c.find('failure').get('message','') for c in failed]
            if name=='production':
                assert proc.returncode==1 and len(failed)==4 and all(any(x in c.get('name') for x in ['order','product']) for c in failed),(proc.stdout,proc.stderr)
                assert all(any(x in m for x in ['composite Noapay entry','composite IPN']) for m in messages),messages
                (HERE/'production-failures.json').write_text(json.dumps({c.get('classname')+'::'+c.get('name'):c.find('failure').get('message','') for c in failed},indent=2)+'\n')
            elif name=='reference':assert proc.returncode==0 and not failed,(name,proc.stdout,proc.stderr)
            elif name.startswith('fixture_substitution_'):
                assert proc.returncode==1 and failed and all('native ' in m and 'representation at reference boundary' in m for m in messages),(name,proc.stdout)
            elif name.startswith('row_regression_'):
                assert proc.returncode==1 and failed and any('native' in c.get('name') for c in failed),(name,proc.stdout)
                # GET exceptions are deliberately translated by actual HTTP handling.
                assert any('get' in m or 'unexpected HTTP500' in m for m in messages),(name,messages)
            else:
                assert proc.returncode==1 and failed,(name,proc.stdout,proc.stderr)
                assert all(m.startswith(('AssertionError:','assert ')) and 'HTTP500' not in m for m in messages),(name,proc.stdout)
                if name in {entry+'_'+mode for entry in ['noapay','ipn'] for mode in ['omit','late']}:
                    assert any('composite Noapay entry' in m or 'composite IPN' in m for m in messages),(name,messages)
                assert set(c.get('classname')+'::'+c.get('name') for c in failed)==set(oracles[name]['intended_failed_ids']),(name,messages)
                assert sorted(set(m.splitlines()[0] for m in messages))==oracles[name]['intended_assertions'],(name,messages)
                assert any('test_admin_noapay_entry' in c.get('name') or 'test_signed_nowpayments_ipn' in c.get('name') for c in failed),(name,messages)
            evidence['records'].append({'name':name,'disposition':'declared_missing_T053' if name=='production' else 'passed' if name=='reference' else 'reference_defect_detected' if name.startswith('row_regression_') or name.startswith('fixture_substitution_') else 'killed','command':command,'cwd':str(scratch),'generated_source_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'generated_test_sha256':{p:sha(scratch/p) for p in PACKET},'cases':len(cases),'collected_ids':[c.get('classname')+'::'+c.get('name') for c in cases],'failed_ids':[c.get('classname')+'::'+c.get('name') for c in failed],'failure_messages':messages,'log_sha256':hashlib.sha256(proc.stdout.encode()).hexdigest()})
            (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
            print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
        assert all(sha(ROOT/p)==v for p,v in pins.items())
    evidence['scratch_cleaned']=not owned.exists()
    (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
if __name__=='__main__':main()
