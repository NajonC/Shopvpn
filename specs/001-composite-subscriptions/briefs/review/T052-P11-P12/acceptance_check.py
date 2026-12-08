"""Run independent saved-suite reconciliation, closure audit and read-only preservation."""
from pathlib import Path
import os
import subprocess
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
for script in ['reconcile.py','closure_audit.py','preserve.py']:
    subprocess.run([sys.executable,'-B',str(HERE/script)],cwd=ROOT,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),check=True)
