"""Verify real production mutations and the unchanged full final tree in one run."""
from pathlib import Path
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    for script in ["verify.py", "full.py"]:
        subprocess.run([sys.executable, "-B", str(HERE / script)],
                       cwd=HERE.parents[4], env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
