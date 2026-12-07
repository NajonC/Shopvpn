"""Launch bounded verification outside the disposable provider-turn cgroup."""
from pathlib import Path
import os
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
THREAD = "mcp:launch:8e5befe8bda3a2ccf566b9289502177c8db2e068e46c08a6a12fa6a7784fc70b"

if __name__ == "__main__":
    command = [
        "systemd-run", "--user", "--scope", "--quiet",
        f"--unit=shopvpn-t052-acceptance-{uuid.uuid4().hex[:12]}",
        sys.executable, "-B", str(ROOT / ".agents/skills/speckit-delegate/scripts/verification_runner.py"),
        "start", "--label", "T052 batch1 isolated-scope complete offline and mutations",
        "--thread", THREAD, "--t3", str(HERE / "t3_json_cli.py"),
        "--timeout", "1800", "--kill-grace", "15",
    ]
    for p in [
        "composite/identification.py",
        "config_delivery.py",
        "direct_panel_provision.py",
        "reseller_auto_provision.py",
        "database.py",
        "tests/integration/test_composite_t052_identification_and_delivery_origin.py",
        "tests/integration/test_composite_card_expiry_finding3.py",
    ]:
        command += ["--source-file", str(ROOT / p)]
    for p in ["full.py", "full-config.json", "mutations.py", "verify.py", "acceptance.py", "t3_json_cli.py", "launch.py", "entry.json"]:
        command += ["--source-file", str(HERE / p)]
    command += ["--", str(ROOT / ".venv/bin/python"), "-B", str(HERE / "acceptance.py")]
    subprocess.run(command, cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
