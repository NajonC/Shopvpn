"""Exact partition0 membership/pytest flags in source-only owned scratch, observed only."""
from pathlib import Path
import hashlib,json,subprocess,os,sys,tempfile,shutil,resource
HERE=Path(__file__).resolve().parent;ROOT=Path('/home/nojan/projects/shopvpn-develop/Shopvpn')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
a=json.loads((ROOT/'specs/001-composite-subscriptions/briefs/review/T050-R-P25/fresh/full-inputs.json').read_text())
original=Path(a['diagnostics'])/'part0.args';assert original.exists()
record={'inputs':a['inputs'],'original_argfile':str(original),'original_argfile_sha256':sha(original),'driver_sha256':sha(Path(__file__)),'observer_sha256':sha(HERE/'fdobserve.py'),'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True),'driver_nofile':resource.getrlimit(resource.RLIMIT_NOFILE),'diagnostic_credit':0}
with tempfile.TemporaryDirectory(prefix='batch88-P25-fd-source-') as directory:
    owned=Path(directory);scratch=owned/'source';scratch.mkdir()
    for p,s in a['inputs'].items():
        assert sha(ROOT/p)==s;target=scratch/p;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,target)
    for p in ['admin_panel/static','miniapp/static']:(scratch/p).mkdir(parents=True,exist_ok=True)
    cmd=[sys.executable,'-m','pytest','@'+str(original),'--network=deny','-q','-p','no:warnings','-p','no:cacheprovider','--tb=no','--no-summary',f'--basetemp={owned}/pytest-state-0',f'--junitxml={HERE}/part0.xml']
    env=dict(os.environ,PYTHONPATH=str(scratch)+os.pathsep+str(HERE),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1',PYTEST_PLUGINS='fdobserve',BATCH88_FD_LOG=str(HERE/'descriptor-lifetime.ndjson'))
    record.update(command=cmd,cwd=str(scratch),scratch=str(owned),observation_environment={k:env[k] for k in ['PYTHONPATH','PYTEST_PLUGINS','BATCH88_FD_LOG']})
    (HERE/'diagnostic-inputs.json').write_text(json.dumps(record,indent=2))
    with (HERE/'pytest.log').open('x') as log:p=subprocess.run(cmd,cwd=scratch,env=env,stdout=log,stderr=subprocess.STDOUT)
    record['pytest_exit']=p.returncode
    assert all(sha(ROOT/p)==s for p,s in a['inputs'].items())
record['scratch_cleaned']=not owned.exists();(HERE/'diagnostic-result.json').write_text(json.dumps(record,indent=2));print('diagnostic pytest exit',p.returncode,flush=True)
# A diagnostic can complete while reproducing a pytest error. This is never packet acceptance.
