"""Batch106 P13 transient-service launcher using installed verification_runner.py."""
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
BASE = Path("/home/nojan/.local/state/shopvpn-batch106-20261205")
THREAD = "mcp:launch:43c52614e4108808f5cf2dec5e213f34d1467658d1cc2b5fc6112e46ba0773e9"

kind = sys.argv[1]
suffix = sys.argv[2] if len(sys.argv) > 2 else ""
assert kind in ("campaign",)

folder = BASE / ("P13-" + kind + "-launch" + suffix)
folder.mkdir(parents=True, exist_ok=True)
unit = f"shopvpn-batch106-p13-{kind}" + suffix + ".service"
relative = "specs/001-composite-subscriptions/briefs/review/T050-CG-P13"

cmd = [
    str(ROOT / ".venv/bin/python"),
    "-B",
    str(ROOT / ".agents/skills/speckit-delegate/scripts/verification_runner.py"),
    "start",
    "--label",
    f"batch106 T050-CG-P13 {kind}",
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
files = [
    f"{relative}/verify.py",
    f"{relative}/variants.py",
    f"{relative}/launch.py",
    "tests/integration/test_composite_renewal_origin_and_webhook_guards.py",
    "renewal_engine.py",
    "admin_panel/server.py",
    "handlers_admin.py",
    "handlers_user.py",
    "miniapp/server.py",
    "database.py",
    "specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py",
]
script = f"{relative}/verify.py"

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
