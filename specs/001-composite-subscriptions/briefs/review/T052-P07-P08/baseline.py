"""Verify the corrected P07 tree and record P08's expected red baseline."""
from pathlib import Path
import json
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]

for packet, expected in [("P07", 0), ("P08", 1)]:
    output = Path.home() / ".local/state" / f"t052-b4-{packet.lower()}-review-baseline"
    code = subprocess.run([sys.executable, "-B", str(HERE / "focus.py"), packet,
                           "--output", str(output)], cwd=ROOT,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1")).returncode
    result = json.loads((output / "summary.json").read_text())
    (HERE / ("P07-focused.json" if packet == "P07" else "prechange-P08.json")).write_text(
        json.dumps(result, indent=2) + "\n")
    assert code == expected and result["errors"] == result["skips"] == 0, result
    print(packet, result["cases"], result["passes"], len(result["failures"]), flush=True)
