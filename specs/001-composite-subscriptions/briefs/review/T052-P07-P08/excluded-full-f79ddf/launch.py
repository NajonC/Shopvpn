"""Launch bounded verification outside the disposable provider-turn cgroup."""
from pathlib import Path
import os
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
THREAD = "mcp:launch:3d0aec9bda63fe066d1512f7cb8794fe62391778ba327dc50f61c1237caecd58"

if __name__ == "__main__":
    command = [
        "systemd-run", "--user", "--scope", "--quiet",
        f"--unit=shopvpn-t052-b4-acceptance-{uuid.uuid4().hex[:12]}",
        sys.executable, "-B", str(ROOT / ".agents/skills/speckit-delegate/scripts/verification_runner.py"),
        "start", "--label", "T052 batch4 isolated-scope complete offline and production mutations",
        "--thread", THREAD, "--t3", str(HERE / "t3_json_cli.py"),
        "--timeout", "1800", "--kill-grace", "15",
    ]
    for p in [
        "handlers_admin.py", "admin_panel/server.py", "admin_panel/config_delivery_web.py", "composite/identification.py",
        "tests/integration/test_composite_t052_p07_p08_admin_origins.py",
        "tests/integration/test_composite_t052_p07_reseller_continuations.py",
        "tests/integration/test_composite_t052_p08_web_delivery.py",
        "tests/integration/test_composite_t052_p08_web_management.py",
        "tests/integration/test_composite_web_admin_stock_alerts.py",
    ]:
        command += ["--source-file", str(ROOT / p)]
    for p in ["full.py", "full-config.json", "mutations.py", "verify.py", "acceptance.py", "t3_json_cli.py", "launch.py", "entry.json", "mutation-evidence-initial.json", "verify-initial.py", "mutations-initial.py"]:
        command += ["--source-file", str(HERE / p)]
    command += ["--", str(ROOT / ".venv/bin/python"), "-B", str(HERE / "acceptance.py"), str(HERE / "mutation-evidence-initial.json")]
    subprocess.run(command, cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
