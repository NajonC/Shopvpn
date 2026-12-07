"""Run isolated production mutations, then the complete final-tree suite."""
from pathlib import Path
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent

if __name__ == "__main__":
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHON_DOTENV_DISABLED="1")
    for script in ["verify.py", "full.py"]:
        subprocess.run([sys.executable, "-B", str(HERE / script)] + (sys.argv[1:] if script == "verify.py" else []), cwd=HERE.parents[4], env=env, check=True)
