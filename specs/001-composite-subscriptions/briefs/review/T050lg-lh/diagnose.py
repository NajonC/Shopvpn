"""Source-only, network-denied diagnostic. No acceptance or mutation counts."""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
pins={p:sha(ROOT/p) for p in paths if p and (ROOT/p).is_file() and Path(p).suffix=='.py'}
evidence={'purpose':'C12 blocker investigation only; zero acceptance counts','inputs':pins,
 'interpreter':sys.executable,'interpreter_sha256':sha(Path(sys.executable).resolve()),
 'dependencies':subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True),
 'tool_sha256':{p.name:sha(p) for p in HERE.glob('*.py')}}
with tempfile.TemporaryDirectory(prefix='B04-C12-diagnostic-') as directory:
 scratch=Path(directory); source=scratch/'source';source.mkdir(); results=scratch/'diagnostics';results.mkdir()
 for rel in paths:
  p=Path(rel)
  if not rel or p.suffix!='.py' or (len(p.parts)>1 and p.parts[0] not in {'tests','composite','panel_providers','admin_panel','miniapp'}):continue
  dest=source/p;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,dest)
 for p in ('miniapp/static','admin_panel/static'):(source/p).mkdir(parents=True,exist_ok=True)
 shutil.copyfile(HERE/'diagnostic_test.py',source/'tests/test_B04_C12_diagnostic.py')
 env=dict(os.environ,PYTHONPATH=str(source),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1',B04_DIAGNOSTICS=str(results))
 command=[sys.executable,'-m','pytest','tests/test_B04_C12_diagnostic.py','--network=deny','-q','--tb=short','-p','no:cacheprovider',f'--basetemp={scratch}/pytest-state',f'--junitxml={scratch}/result.xml']
 proc=subprocess.run(command,cwd=source,env=env,capture_output=True,text=True,timeout=120)
 evidence.update(scratch=str(scratch),source=str(source),command=command,exit_code=proc.returncode,stdout=proc.stdout,stderr=proc.stderr)
 evidence['observations']={p.stem:json.loads(p.read_text()) for p in results.glob('*.json')}
 evidence['xml']=(scratch/'result.xml').read_text() if (scratch/'result.xml').exists() else None
 assert all(sha(ROOT/p)==v for p,v in pins.items())
evidence['scratch_cleaned']=not scratch.exists()
(HERE/'diagnostic-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
print(proc.stdout,flush=True)
print('observations:',sorted(evidence['observations']),'; diagnostic exit:',proc.returncode,flush=True)
sys.exit(proc.returncode)
