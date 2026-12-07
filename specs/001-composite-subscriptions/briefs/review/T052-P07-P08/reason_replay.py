"""Replay changed downstream diagnostics independently of first-line comparison."""
from pathlib import Path
from contextlib import contextmanager
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


class Probe:
    def __init__(self):
        self.records = {}

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_makereport(self, item, call):
        report = yield
        if report.when == "call":
            m = item.funcargs["mini"]
            background = getattr(m, "background", getattr(m, "background_errors", []))
            with m.db._get_conn() as conn:
                configs = [list(r) for r in conn.execute("SELECT id,is_used,assigned_user_id,order_id FROM configs ORDER BY id")]
            order = m.db.get_order(m.oid)
            self.records[item.nodeid] = {
                "failed": report.failed,
                "events": getattr(m, "events", None),
                "trace": m.trace,
                "configs": configs,
                "order": {k: order[k] for k in ["id", "status", "user_id", "quantity", "final_price", "wallet_used"]},
                "wallet": [m.db.get_wallet_credit(item.module.BUYER), m.db.get_wallet_credit(item.module.REF)],
                "referral_consumed": m.db.get_user(item.module.BUYER)["referral_first_purchase_rewarded"],
                "main_error": repr(getattr(m, "main_error", getattr(m, "error", None))),
                "message_count": len(m.messages),
                "delivery_count": len(m.delivery),
                "photo_count": len(m.photos),
                "background": [(type(e).__name__, str(e)) for e in background],
            }
        return report


def execute(output, identities):
    probe = Probe()
    code = pytest.main([*identities, "--network=deny", "-q", "--tb=no", "-p", "no:cacheprovider",
                       "-p", "no:warnings", f"--junitxml={output}.xml"], plugins=[probe])
    assert code == 1 and len(probe.records) == 20 and all(r["failed"] for r in probe.records.values())
    tree = ET.parse(str(output) + ".xml")
    assert not list(tree.iter("error")) and not list(tree.iter("skipped"))
    failures = {c.get("classname") + "::" + c.get("name"): c.find("failure").get("message", "") for c in tree.iter("testcase")}
    Path(str(output) + ".json").write_text(json.dumps({"states": probe.records, "failures": failures}, indent=2) + "\n")


def main():
    old = json.loads((HERE.with_name("T052-P05-P06") / "offline-failures.json").read_text())
    new = json.loads((HERE / "offline-failures.json").read_text())
    selected = {k: v for k, v in new.items() if "background=[ValueError('composite_unsupported')]" in v or "background_errors=[ValueError('composite_unsupported')]" in v}
    assert len(selected) == 20
    identities = sorted(k.split("::")[0].replace(".", "/") + ".py::" + k.split("::")[1] for k in selected)
    inputs = json.loads((HERE / "full-inputs.json").read_text())["inputs"]
    paths = [p for p in inputs if Path(p).suffix == ".py" and (len(Path(p).parts) == 1 or Path(p).parts[0] in {"tests", "composite", "panel_providers", "admin_panel", "miniapp"})]
    paths += [str(Path(__file__).relative_to(ROOT)), "manage.sh"]
    pins = {p: sha(ROOT / p) for p in paths}
    logs = Path(tempfile.mkdtemp(prefix="t052-batch4-reason-review-", dir=Path.home() / ".local/state"))
    scratch = Path(subprocess.check_output(["mktemp", "-d", "/tmp/t052-b4-reason-XXXXXXXX"], text=True).strip())
    try:
        for p in paths:
            dest = scratch / p
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / p, dest)
        for p in ["admin_panel/static", "miniapp/static"]:
            (scratch / p).mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(scratch), PYTHON_DOTENV_DISABLED="1")
        script = scratch / Path(__file__).relative_to(ROOT)
        for name in ["reviewed-final", "old-delivery-only"]:
            if name == "old-delivery-only":
                source = subprocess.check_output(["git", "show", "599d19f65cba3dd7646b1d256db50a7a37bc0a88:admin_panel/config_delivery_web.py"], cwd=ROOT)
                (scratch / "admin_panel/config_delivery_web.py").write_bytes(source)
            with (logs / (name + ".log")).open("w") as stream:
                subprocess.run([sys.executable, "-B", str(script), "_execute", str(logs / name), *identities],
                               cwd=scratch, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=120)
        before = json.loads((logs / "old-delivery-only.json").read_text())
        after = json.loads((logs / "reviewed-final.json").read_text())
        assert before["states"].keys() == after["states"].keys()
        for node, state in after["states"].items():
            prior = before["states"][node]
            assert state["background"] == [["ValueError", "composite_unsupported"]] and prior["background"] == []
            assert state["delivery_count"] == state["photo_count"] == 0
            assert prior["delivery_count"] > 0 and prior["photo_count"] > 0
            fields = set(state) - {"background", "delivery_count", "photo_count"}
            assert all(state[k] == prior[k] for k in fields), node
        result = {}
        for key in selected:
            assert after["failures"][key].splitlines()[0] == old[key].splitlines()[0] == new[key].splitlines()[0]
            result[key] = {"before": old[key], "after": new[key], "disposition": "reviewed downstream T053 diagnostic change; same upstream claim/referral/settlement failure, scheduled legacy web delivery now refuses before QR/send", "independent_replay": "old-delivery-only vs reviewed-final; upstream SQL/wallet/referral/trace/message/error state identical; final0QR/0delivery and explicitValueError; old delivery produced QR/links"}
        (HERE / "reviewed-reason-changes.json").write_text(json.dumps(result, indent=2) + "\n")
        assert all(sha(ROOT / p) == v for p, v in pins.items())
    finally:
        shutil.rmtree(scratch)
    record = {"cases": 20, "paired_executions": 40, "expected_inherited_failures": 40,
              "semantic_changes_verified": 20, "upstream_state_preserved": True,
              "source_unchanged": True, "scratch_cleaned": not scratch.exists(),
              "diagnostics": str(logs), "inputs": pins,
              "diagnostic_hashes": {p.name: sha(p) for p in logs.iterdir()}}
    (HERE / "reason-review.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps({k: v for k, v in record.items() if k not in {"inputs", "diagnostic_hashes"}}))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "_execute":
        execute(Path(sys.argv[2]), sys.argv[3:])
    else:
        main()
