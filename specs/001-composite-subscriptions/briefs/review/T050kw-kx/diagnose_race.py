"""One unchanged T016 diagnostic in the exact reviewed source snapshot; no patches."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,tempfile
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[4]
inputs=json.loads((HERE/'full-inputs.json').read_text());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert all(sha(ROOT/p)==v for p,v in inputs['inputs'].items())
record={'kind':'diagnostic_only_no_acceptance_counts','full_run':'1fd21057d514491999559aeb067e9f85','source_test_tool_inputs_unchanged':True,'test':'tests/characterization/test_order_approval.py::test_web_concurrent_approvals_settle_once'}
with tempfile.TemporaryDirectory(prefix='batch70-T016-diagnostic-') as directory:
    scratch=Path(directory);source=scratch/'source';source.mkdir()
    for p in inputs['inputs']:
        target=source/p;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/p,target)
    for p in ['admin_panel/static','miniapp/static']:(source/p).mkdir(parents=True,exist_ok=True)
    xml=scratch/'result.xml';command=[sys.executable,'-m','pytest',record['test'],'--network=deny','-q','--tb=line',f'--basetemp={scratch}/pytest-state',f'--junitxml={xml}']
    env=dict(os.environ,PYTHONPATH=str(source),PYTHONDONTWRITEBYTECODE='1',PYTHON_DOTENV_DISABLED='1')
    result=subprocess.run(command,cwd=source,env=env,capture_output=True,text=True,timeout=60)
    record.update(command=command,cwd=str(source),exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr,xml_sha256=sha(xml))
    tree=ET.parse(xml);cases=list(tree.iter('testcase'))
    record.update(cases=len(cases),failures=len(list(tree.iter('failure'))),errors=len(list(tree.iter('error'))),skips=len(list(tree.iter('skipped'))))
record['scratch_cleaned']=not Path(directory).exists()
(HERE/'race-diagnostic.json').write_text(json.dumps(record,indent=2)+'\n')
print(json.dumps(record,indent=2))
