"""Launch verification in a user scope with explicit worker routing and clean JSON."""
from pathlib import Path
import os
import subprocess
import sys
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
THREAD = "mcp:launch:e9fe4ae42220e7ea40bd1224d8a11639649c7e911f7a53ab985861136366724b"

if __name__ == "__main__":
    label, *command = sys.argv[1:]
    args = [
        "systemd-run", "--user", "--scope", "--quiet",
        f"--unit=shopvpn-t053-b7-{uuid.uuid4().hex[:12]}",
        sys.executable, "-B", str(ROOT / ".agents/skills/speckit-delegate/scripts/verification_runner.py"),
        "start", "--label", label, "--thread", THREAD,
        "--t3", str(HERE / "t3_json_cli.py"), "--timeout", "1800", "--kill-grace", "15",
    ]
    for path in [ROOT / "handlers_user.py", ROOT / "composite/identification.py"]:
        args += ["--source-file", str(path)]
    for path in sorted(HERE.glob("*.py")) + sorted(HERE.glob("*targets.json")) + [HERE / "full-config.json", HERE / "runtime-baseline-batch5.json", HERE / "mutation-plan.json", HERE / "boundary-refinement.json"] + sorted((ROOT / "tests/integration").glob("test_composite_t053_p1[34]*.py")):
        args += ["--source-file", str(path)]
    args += ["--", *command]
    subprocess.run(args, cwd=ROOT, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), check=True)
