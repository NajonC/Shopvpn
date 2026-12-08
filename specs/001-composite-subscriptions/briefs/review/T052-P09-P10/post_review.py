"""Independent changed-reason replay, raw result reconciliation and preservation."""
from pathlib import Path
import os
import resource
import subprocess
import sys

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_NOFILE, (1048576, 1048576))
    for script in ["reason_review.py", "reconcile.py", "closure_audit.py", "preserve.py"]:
        subprocess.run([sys.executable, "-B", str(HERE / script)], cwd=HERE.parents[4],
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
