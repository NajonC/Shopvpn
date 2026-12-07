"""Launch bounded verification outside the disposable provider-turn cgroup."""
from pathlib import Path
import os
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
THREAD = "mcp:launch:3b065905493b0b34791f7519ababbc2b192ca47328a37c992fb4f9d5eb7dbad1"

if __name__ == "__main__":
    command = [
        "systemd-run", "--user", "--scope", "--quiet",
        f"--unit=shopvpn-t052-b2-acceptance-{uuid.uuid4().hex[:12]}",
        sys.executable, "-B", str(ROOT / ".agents/skills/speckit-delegate/scripts/verification_runner.py"),
        "start", "--label", "T052 batch2 isolated-scope complete offline and mutations",
        "--thread", THREAD, "--t3", str(HERE / "t3_json_cli.py"),
        "--timeout", "1800", "--kill-grace", "15",
    ]
    for p in [
        "database.py",
        "composite/identification.py",
        "abangateway_payment.py",
        "blupal_payment.py",
        "noapay_payment.py",
        "crypto_payment.py",
        "card_to_card_payment.py",
        "tests/integration/test_composite_t052_identification_and_delivery_origin.py",
        "tests/integration/test_composite_t052_p03_database_boundaries.py",
        "tests/integration/test_composite_t052_p04_payment_engines.py",
    ]:
        command += ["--source-file", str(ROOT / p)]
    for p in ["full.py", "full-config.json", "mutations.py", "verify.py", "acceptance.py", "t3_json_cli.py", "launch.py", "entry.json"]:
        command += ["--source-file", str(HERE / p)]
    command += ["--", str(ROOT / ".venv/bin/python"), "-B", str(HERE / "acceptance.py")]
    subprocess.run(command, cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
