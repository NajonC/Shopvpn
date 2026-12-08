"""Independent offline reconciliation and read-only preservation; no test reexecution."""
from pathlib import Path
import os
import subprocess
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
for script in ['reconcile.py','preserve.py']:
    subprocess.run([sys.executable,'-B',str(HERE/script)],cwd=ROOT,
                   env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),check=True)
