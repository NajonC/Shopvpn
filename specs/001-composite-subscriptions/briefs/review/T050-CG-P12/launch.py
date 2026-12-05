"""Batch105 P12 transient-service launcher using installed verification_runner.py."""
from pathlib import Path
import datetime
import hashlib
import json
import os
import resource
import select
import subprocess
import sys

ROOT = Path("/home/nojan/projects/shopvpn-develop/Shopvpn")
BASE = Path("/home/nojan/.local/state/shopvpn-batch105-20261205")
THREAD = "mcp:launch:ea50df750a1f93f27f8feec68be49b949aa2d00f6ffb04aee9a20d10a2256ded"

kind = sys.argv[1]
suffix = sys.argv[2] if len(sys.argv) > 2 else ""
assert kind in ("campaign", "full")

folder = BASE / ("P12-" + kind + "-launch" + suffix)
folder.mkdir(parents=True, exist_ok=True)
unit = f"shopvpn-batch105-p12-{kind}" + suffix + ".service"
relative = "specs/001-composite-subscriptions/briefs/review/T050-CG-P12"

cmd = [
    str(ROOT / ".venv/bin/python"),
    "-B",
    str(ROOT / ".agents/skills/speckit-delegate/scripts/verification_runner.py"),
    "start",
    "--label",
    f"batch105 T050-CG-P12 {kind}",
    "--thread",
    THREAD,
    "--t3",
    str(BASE / "t3-quiet"),
    "--t3-base-dir",
    "/home/nojan/.t3",
    "--timeout",
    "1800",
    "--kill-grace",
    "15",
]
if kind == "campaign":
    files = [
        f"{relative}/verify.py",
        f"{relative}/variants.py",
        f"{relative}/launch.py",
        "tests/integration/test_composite_provider_multiitem_request_text.py",
        "handlers_user.py",
        "handlers_admin.py",
        "miniapp/server.py",
        "database.py",
        "specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py",
    ]
    script = f"{relative}/verify.py"
else:
    files = [
        f"{relative}/full.py",
        f"{relative}/full-config.json",
        f"{relative}/batch105_expected_failures.json",
        f"{relative}/launch.py",
        "tests/integration/test_composite_extra_gateway_premigration_and_multiitem.py",
        "tests/integration/test_composite_provider_multiitem_request_text.py",
        "specs/001-composite-subscriptions/briefs/review/T050-CG-P10/offline-failures.json",
        "specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py",
    ]
    script = f"{relative}/full.py"

for f in files:
    cmd += ["--source-file", f]
cmd += ["--", str(ROOT / ".venv/bin/python"), "-B", script]

record = {
    "command": cmd,
    "cwd": str(ROOT),
    "launcher_pid": os.getpid(),
    "launcher_cgroup": Path("/proc/self/cgroup").read_text(),
    "launcher_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "nofile": resource.getrlimit(resource.RLIMIT_NOFILE),
    "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
}
(folder / "preflight-record.json").write_text(json.dumps(record, indent=2) + "\n")
assert record["nofile"] == (1048576, 1048576) and unit in record["launcher_cgroup"], record

p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
(folder / "launch.stdout").write_text(p.stdout)
(folder / "launch.stderr").write_text(p.stderr)
if p.returncode:
    raise SystemExit(p.returncode)

data = json.loads(p.stdout)
record.update(data)
record["worker_cgroup"] = Path(f"/proc/{data['worker_pid']}/cgroup").read_text()
assert unit in record["worker_cgroup"], record
(folder / "launch-record.json").write_text(json.dumps(record, indent=2) + "\n")
print(p.stdout, flush=True)

fd = os.pidfd_open(data["worker_pid"])
select.select([fd], [], [])
os.close(fd)
record["worker_exited_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
(folder / "launch-record.json").write_text(json.dumps(record, indent=2) + "\n")
