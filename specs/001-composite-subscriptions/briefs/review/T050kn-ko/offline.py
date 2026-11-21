"""One complete offline suite in isolated file partitions, exact combined comparison.
No source changes or test selection reduction. Avoid global pytest retention cleanup.
"""
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
layout=json.loads((HERE/'suite-layout.json').read_text())
xml=Path(sys.argv[1]);scratch=Path(tempfile.mkdtemp(prefix='T050kn-ko-offline-'))
(HERE/'offline-output.json').write_text(json.dumps({'scratch':str(scratch),'xml':str(xml),'partition_logs':[str(scratch/f'part{i}.log') for i in range(2)]},indent=2))
processes=[];streams=[]
for i,paths in enumerate(layout['partitions']):
    out=(scratch/f'part{i}.log').open('w');streams.append(out)
    command=[sys.executable,'-m','pytest',*paths,'--network=deny','-q','-p','no:warnings','-p','no:cacheprovider','--tb=no','--no-summary',f'--basetemp={scratch}/pytest-state-{i}',f'--junitxml={scratch}/part{i}.xml']
    processes.append(subprocess.Popen(command,stdout=out,stderr=subprocess.STDOUT))
codes=[p.wait() for p in processes]
for out in streams:out.close()
assert all(code in (0,1) for code in codes),codes
root=ET.Element('testsuites');ids=[]
for i in range(2):
    tree=ET.parse(scratch/f'part{i}.xml')
    for suite in tree.getroot():root.append(suite)
    for c in tree.iter('testcase'):ids.append(c.get('classname')+'::'+c.get('name'))
assert len(ids)==len(set(ids))==layout['test_count']
assert hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest()==layout['ids_sha256']
ET.ElementTree(root).write(xml,encoding='unicode')
subprocess.run([sys.executable,str(HERE/'compare.py'),str(xml),str(HERE.parent/'T050kl-km/offline-failures.json')],check=True)
print('Complete suite: disjoint partitions, exact collection identity, saved logs',str(scratch),flush=True)
