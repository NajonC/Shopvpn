"""Independent P09 check followed by the pre-implementation P10 baseline."""
from pathlib import Path
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]

if __name__ == "__main__":
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    for packet, output in [("P09", "t052-batch5-review-p09"), ("P10", "t052-batch5-prechange-p10")]:
        result = subprocess.run([sys.executable, "-B", str(HERE / "focus.py"), packet,
                                 "--output", str(Path.home() / ".local/state" / output)], cwd=ROOT, env=env)
        if packet == "P09" and result.returncode:
            sys.exit(result.returncode)
    sys.exit(result.returncode)
