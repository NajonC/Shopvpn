"""Source-only scratch runner; real callback/verifier/SQL, synthetic remote/Telegram."""
from pathlib import Path
import ast,hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
from variants import variants,SOURCES
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
PACKET=['tests/integration/test_composite_reseller_request_callers.py']
DEPENDENCIES=['specs/001-composite-subscriptions/briefs/review/T050jj-jk/variants.py','specs/001-composite-subscriptions/briefs/review/T050jr-js/variants.py']
TESTS=PACKET+['tests/characterization/test_unsupported_surfaces.py']

def main():
    inputs={p:(ROOT/p).read_text() for p in SOURCES}
    variants_list=list(variants(*(inputs[p] for p in SOURCES)))
    assert len({x[0] for x in variants_list})==len(variants_list)
    for name,*texts in variants_list:
        for s in texts:ast.parse(s)
        if name!='reference':assert texts!=list(variants_list[0][1:]),name
    if '--preflight' in sys.argv:print('valid transformations',len(variants_list));return
    evidence={'hashes':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES+TESTS+DEPENDENCIES+[str((HERE/'variants.py').relative_to(ROOT)),str((HERE/'verify.py').relative_to(ROOT)),str((HERE/'verify.py').relative_to(ROOT))]},'records':[]}
    with tempfile.TemporaryDirectory(prefix='T050jx-jy-review-') as directory:
        scratch=Path(directory)
        evidence["scratch"]=str(scratch)
        paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')+PACKET+DEPENDENCIES
        for rel in set(paths):
            p=Path(rel)
            if rel in DEPENDENCIES:
                target=scratch/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,target);continue
            if p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
            target=scratch/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/rel,target)
        (scratch/'miniapp/static').mkdir(parents=True,exist_ok=True)
        (scratch/'admin_panel/static').mkdir(parents=True,exist_ok=True)
        env=dict(os.environ,PYTHONPATH=str(scratch),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1')
        subprocess.run([sys.executable,'-c','from tests._harness.legacy_bot import use_synthetic_bot_settings;use_synthetic_bot_settings();import tests;from pathlib import Path;assert Path(tests.__file__).is_relative_to(Path.cwd())'],cwd=scratch,env=env,check=True)
        for name,*texts in variants_list:
            for p,s in zip(SOURCES,texts):(scratch/p).write_text(s)
            xml=scratch/'result.xml'
            selected=TESTS if name=='reference' else PACKET
            if name in ('missing__resreq_finalize','overstrict__resreq_finalize','late__resreq_finalize','wrong_request_owner','wrong_request_quantity','wrong_request_product','suppress_admin'):selected=selected+['-k','finalize']
            if name=='nonfixed_forbidden':selected=selected+['-k','nonfixed']
            proc=subprocess.run([sys.executable,'-m','pytest',*selected,'--network=deny','-q','--tb=line',f'--basetemp={scratch}/pytest-state',*([] if name=='reference' else ['-x']),f'--junitxml={xml}'],cwd=scratch,env=env,capture_output=True,text=True,timeout=1800)
            tree=ET.parse(xml);cases=list(tree.iter('testcase'));failed=[c for c in cases if c.find('failure') is not None]
            assert cases and not list(tree.iter('error')) and not list(tree.iter('skipped')),(name,proc.stdout,proc.stderr)
            if name == 'reference':assert proc.returncode==0 and not failed,(proc.stdout,proc.stderr)
            else:
                assert proc.returncode==1 and failed,(name,proc.stdout,proc.stderr)
                assert all(any(x in c.find('failure').get('message','').lower() for x in ['assert','did not raise']) or ((name.startswith('overstrict_') or name=='nonfixed_forbidden') and c.find('failure').get('message','') == 'ValueError: composite_unsupported' and c.get('classname') == 'tests.integration.test_composite_reseller_request_callers') for c in failed),(name,proc.stdout)
            evidence['records'].append({'name':name,'disposition':'passed' if name=='reference' else 'killed','source_sha256':{p:hashlib.sha256(s.encode()).hexdigest() for p,s in zip(SOURCES,texts)},'failure_messages':[c.find('failure').get('message','') for c in failed],'cases':len(cases),'failed_ids':[c.get('classname')+'::'+c.get('name') for c in failed]})
            (HERE/'evidence.json').write_text(json.dumps(evidence,indent=2))
            print(name,evidence['records'][-1]['disposition'],len(cases),flush=True)
if __name__=='__main__':main()
