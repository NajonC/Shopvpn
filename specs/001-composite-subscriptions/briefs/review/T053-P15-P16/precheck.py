"""Independent P15 check and P16 test-first evidence; no source mutations."""
from pathlib import Path
import json
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
OUT = Path('/home/nojan/.local/state/shopvpn-t053-batch8-precheck')

if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = json.loads((HERE.with_name('T053-P13-P14') / 'offline-failures.json').read_text())
    for packet in ['P15', 'P16']:
        target = OUT / packet
        with (OUT / (packet + '.log')).open('w') as stream:
            result = subprocess.run([sys.executable, '-B', str(HERE / 'focus.py'), packet, '--output', str(target)],
                cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), stdout=stream, stderr=subprocess.STDOUT)
        summary = json.loads((target / 'summary.json').read_text())
        assert summary['errors'] == summary['skips'] == 0, summary
        if packet == 'P15':
            assert result.returncode == 0 and summary['cases'] == summary['passes'] == 606, summary
        else:
            assert result.returncode == 1
            new = {k: v for k, v in summary['failures'].items() if 'test_composite_t053_p16_checkout_boundaries' in k}
            assert len(new) == 6, new
            assert set(summary['failures']) - set(new) <= set(baseline)
            assert all(v.startswith(('Failed: DID NOT RAISE ValueError', 'AssertionError')) for v in summary['failures'].values())
        (HERE / (('focus-' if packet == 'P15' else 'prechange-') + packet + '.json')).write_text(json.dumps(summary, indent=2) + '\n')
        print(json.dumps({k: v for k, v in summary.items() if k != 'failures'}), flush=True)
