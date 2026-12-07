"""Launch bounded verification outside the disposable provider-turn cgroup."""
from pathlib import Path
import os
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
THREAD = "mcp:launch:afc56d7a175e5069960585db9bc420528b921703912277446d5fc57a456e19bb"

if __name__ == "__main__":
    command = [
        "systemd-run", "--user", "--scope", "--quiet",
        f"--unit=shopvpn-t052-b3-acceptance-{uuid.uuid4().hex[:12]}",
        sys.executable, "-B", str(ROOT / ".agents/skills/speckit-delegate/scripts/verification_runner.py"),
        "start", "--label", "T052 batch3 isolated-scope complete offline and mutations",
        "--thread", THREAD, "--t3", str(HERE / "t3_json_cli.py"),
        "--timeout", "1800", "--kill-grace", "15",
    ]
    for p in [
        "extra_gateway_payment.py",
        "extra_gateway_user.py",
        "extra_gateway_admin.py",
        "tests/integration/test_composite_t052_p05_extra_gateway_payment.py",
        "tests/integration/test_composite_t052_p06_extra_gateway_adapters.py",
    ]:
        command += ["--source-file", str(ROOT / p)]
    for p in ["full.py", "full-config.json", "mutations.py", "verify.py", "acceptance.py", "t3_json_cli.py", "launch.py", "entry.json"]:
        command += ["--source-file", str(HERE / p)]
    command += ["--", str(ROOT / ".venv/bin/python"), "-B", str(HERE / "acceptance.py")]
    subprocess.run(command, cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
