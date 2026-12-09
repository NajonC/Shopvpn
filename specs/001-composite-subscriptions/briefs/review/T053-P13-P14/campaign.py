"""Unchanged final tree: independent focused checks, real mutations, full offline suite."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    logs = Path(tempfile.mkdtemp(prefix='t053-batch7-focus-', dir=Path.home()/'.local/state'))
    saved = {}
    for packet, count in [('P13', 384), ('P14', 502)]:
        command = [sys.executable, '-B', str(HERE/'focus.py'), packet, '--output', str(logs/packet)]
        with (logs/(packet+'.log')).open('w') as stream:
            result = subprocess.run(command, cwd=ROOT, env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'), stdout=stream, stderr=subprocess.STDOUT)
        d = json.loads((logs/packet/'summary.json').read_text())
        assert result.returncode == 0 and d['passes'] == d['cases'] == count and not d['failures'] and d['errors'] == d['skips'] == 0, d
        (HERE/('focus-'+packet+'.json')).write_text(json.dumps(d,indent=2)+'\n')
        print(packet, 'independent focused checks', count, 'passes', flush=True)
    for p in logs.rglob('*'):
        if p.is_file():saved[str(p)] = sha(p)
    (HERE/'focus-saved-diagnostics.json').write_text(json.dumps({'files':saved},indent=2)+'\n')
    subprocess.run([sys.executable, '-B', str(HERE/'verify.py')],cwd=ROOT,check=True)
    subprocess.run([sys.executable, '-B', str(HERE/'full.py')],cwd=ROOT,check=True)


if __name__ == '__main__':
    main()
