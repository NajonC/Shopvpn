"""Launch bounded verification outside the disposable provider-turn cgroup.

Uses the unchanged installed verification runner. The transient user scope holds
the runner and its check process independently of provider-turn cleanup.
"""
from pathlib import Path
import os
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
THREAD = "mcp:launch:303bd823d41a801682266d0e4807257b2997dbc8691f2897d3505282c4dd8d99"

if __name__ == "__main__":
    command = [
        "systemd-run", "--user", "--scope", "--quiet",
        f"--unit=shopvpn-t051-acceptance-{uuid.uuid4().hex[:12]}",
        sys.executable, "-B", str(ROOT / ".agents/skills/speckit-delegate/scripts/verification_runner.py"),
        "start", "--label", "T051 batch1 isolated-scope complete offline and mutations",
        "--thread", THREAD, "--t3", str(HERE / "t3_json_cli.py"),
        "--timeout", "1800", "--kill-grace", "15",
    ]
    for p in ["composite/identification.py", "renewal_engine.py", "tests/integration/test_composite_identification.py", "tests/integration/test_composite_direct_renewal_identification.py"]:
        command += ["--source-file", str(ROOT / p)]
    for p in ["full.py", "full-config.json", "mutations.py", "verify.py", "acceptance.py", "t3_json_cli.py", "launch.py", "reviewed-reason-changes.json"]:
        command += ["--source-file", str(HERE / p)]
    command += ["--", str(ROOT / ".venv/bin/python"), "-B", str(HERE / "acceptance.py")]
    subprocess.run(command, cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
