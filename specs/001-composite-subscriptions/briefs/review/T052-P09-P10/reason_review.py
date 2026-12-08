"""Independent paired replay of every changed downstream T053 diagnostic."""
from pathlib import Path
import dataclasses
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def normalize(value):
    if isinstance(value, sqlite3.Row):
        return normalize(dict(value))
    if isinstance(value, dict):
        return {str(k): normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalize(v) for v in value]
    if dataclasses.is_dataclass(value):
        return normalize(dataclasses.asdict(value))
    if hasattr(value, "model_dump"):
        return normalize(value.model_dump())
    if isinstance(value, str):
        value = re.sub(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?", "<datetime>", value)
        return re.sub(r"0x[0-9a-f]+", "<address>", value)
    if value is None or isinstance(value, (int, float, bool)):
        return value
    return {"type": type(value).__name__}


def database_state(db):
    with db._get_conn() as conn:
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        result = {name: [list(row) for row in conn.execute('SELECT * FROM "' + name + '" ORDER BY 1')]
                  for name in names}
        # Each paired process creates its own synthetic migration template.
        # Only its setup timestamp varies; retain every business timestamp/value.
        if "composite_schema_versions" in result:
            columns = [r[1] for r in conn.execute("PRAGMA table_info(composite_schema_versions)")]
            index = columns.index("applied_at")
            for row in result["composite_schema_versions"]:
                assert isinstance(row[index], int)
                row[index] = "<fixture-migration-applied-at>"
        return normalize(result)


def fsm_state(state):
    if state is None:
        return None
    storage = getattr(getattr(state, "storage", None), "storage", None)
    key = getattr(state, "key", None)
    if storage is not None and key is not None:
        record = storage.get(key)
        return normalize({"state": record.state, "data": record.data}) if record else None
    return {"type": type(state).__name__}


def raw_database_digest(db):
    with db._get_conn() as conn:
        return hashlib.sha256("\n".join(conn.iterdump()).encode()).hexdigest()


class Observer:
    def __init__(self, output):
        self.output, self.records = output, {}
        self.item, self.seen, self.contexts = None, set(), []

    def profile(self, frame, event, arg):
        if event != "call" or frame.f_code.co_name not in {"_send_card_auto_details", "_send_customgw_invoice"}:
            return
        if Path(frame.f_code.co_filename).name != "handlers_user.py" or id(frame) in self.seen:
            return
        self.seen.add(id(frame))
        values = frame.f_locals
        db = values["db"]
        target = values.get("target", values.get("target_message"))
        state = None
        parent = frame.f_back
        while parent:
            if "state" in parent.f_locals:
                state = parent.f_locals["state"]
                break
            parent = parent.f_back
        log = target.log
        parameters = {k: v for k, v in values.items() if k not in {"db", "target", "target_message"}}
        before = {"helper": frame.f_code.co_name, "parameters": normalize(parameters),
                  "database": database_state(db), "raw_database_sha256": raw_database_digest(db),
                  "telegram": normalize(log.events), "fsm": fsm_state(state)}
        self.contexts.append((before, db, log, state))

    def pytest_runtest_call(self, item):
        self.item, self.seen, self.contexts = item, set(), []
        sys.setprofile(self.profile)

    def pytest_runtest_makereport(self, item, call):
        if call.when != "call":
            return
        sys.setprofile(None)
        self.records[item.nodeid] = [before | {"after": {
            "database": database_state(db), "raw_database_sha256": raw_database_digest(db),
            "telegram": normalize(log.events), "fsm": fsm_state(state)}}
            for before, db, log, state in self.contexts]

    def pytest_sessionfinish(self, session):
        self.output.write_text(json.dumps(self.records, indent=2) + "\n")


def execute():
    import pytest
    output, variant = Path(sys.argv[2]), sys.argv[3]
    changed = json.loads((HERE / "changed-failures.json").read_text())
    targets = [k.split("::")[0].replace(".", "/") + ".py::" + k.split("::", 1)[1] for k in sorted(changed)]
    code = pytest.main([*targets, "--network=deny", "-q", "-p", "no:cacheprovider", "-p", "no:warnings",
                       "--tb=short", f"--junitxml={output}/{variant}.xml"], plugins=[Observer(output / f"{variant}-snapshots.json")])
    assert code == 1


def main():
    config = json.loads((HERE / "full-inputs.json").read_text())
    pins = config["inputs"]
    assert all(sha(ROOT / p) == digest for p, digest in pins.items())
    output = Path(tempfile.mkdtemp(prefix="t052-batch5-paired-reasons-", dir=Path.home() / ".local/state"))
    directory = Path(subprocess.check_output(["mktemp", "-d", "/tmp/t052-batch5-reason-source-XXXXXXXX"], text=True).strip())
    try:
        scratch = directory / "source"
        scratch.mkdir()
        for p in pins:
            target = scratch / p
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / p, target)
        for name in ["reason_review.py", "changed-failures.json"]:
            target = scratch / HERE.relative_to(ROOT) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(HERE / name, target)
        for p in ["admin_panel/static", "miniapp/static"]:
            (scratch / p).mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PYTHONPATH=str(scratch), PYTHONDONTWRITEBYTECODE="1", PYTHON_DOTENV_DISABLED="1")
        sources = ["handlers_user.py", "database.py", "custom_gateway_payment.py"]
        for variant in ["original", "final"]:
            for p in sources:
                (scratch / p).write_bytes(subprocess.check_output(["git", "show", "004f57fe:" + p], cwd=ROOT)
                                          if variant == "original" else (ROOT / p).read_bytes())
            command = [sys.executable, "-B", str(scratch / HERE.relative_to(ROOT) / "reason_review.py"), "_execute", str(output), variant]
            with (output / f"{variant}.log").open("w") as log:
                subprocess.run(command, cwd=scratch, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        changed = json.loads((HERE / "changed-failures.json").read_text())
        snapshots = {v: json.loads((output / f"{v}-snapshots.json").read_text()) for v in ["original", "final"]}
        failures = {}
        for v in snapshots:
            tree = ET.parse(output / f"{v}.xml")
            cases = list(tree.iter("testcase"))
            assert len(cases) == 44 and not list(tree.iter("error")) and not list(tree.iter("skipped"))
            failures[v] = {c.get("classname") + "::" + c.get("name"): c.find("failure").get("message", "")
                           for c in cases if c.find("failure") is not None}
            assert set(failures[v]) == set(changed)
        reviewed = {}
        for key, delta in changed.items():
            assert normalize(failures["original"][key].splitlines()[0]) == normalize(delta["before"].splitlines()[0]), key
            assert normalize(failures["final"][key].splitlines()[0]) == normalize(delta["after"].splitlines()[0]), key
            nodeid = key.split("::")[0].replace(".", "/") + ".py::" + key.split("::", 1)[1]
            before, after = snapshots["original"][nodeid], snapshots["final"][nodeid]
            assert len(before) == len(after) == 1, (key, len(before), len(after))
            a, b = before[0], after[0]
            assert {k: v for k, v in a.items() if k not in {"after", "raw_database_sha256"}} == {k: v for k, v in b.items() if k not in {"after", "raw_database_sha256"}}, key
            assert a["raw_database_sha256"] == a["after"]["raw_database_sha256"], key
            assert b["raw_database_sha256"] == b["after"]["raw_database_sha256"], key
            assert a["after"]["database"] == b["after"]["database"] == b["database"], key
            assert a["after"]["fsm"] == b["after"]["fsm"] == b["fsm"], key
            assert b["after"]["telegram"] == b["telegram"], key
            assert a["after"]["telegram"][:len(a["telegram"])] == a["telegram"], key
            assert b["telegram"] or b["fsm"] is not None, key
            reviewed[key] = delta | {"helper": b["helper"], "paired_upstream_parameters_database_fsm_telegram_equal": True,
                "final_guard_no_extra_database_fsm_telegram_effect": True,
                "each_variant_exact_unnormalized_database_digest_unchanged": True,
                "disposition": "T053 upstream acknowledgment/FSM admission remains missing; supported shared lower helper now refuses earlier; no T053 completion claim"}
        assert all(sha(ROOT / p) == digest for p, digest in pins.items())
        (HERE / "reviewed-reason-changes.json").write_text(json.dumps(reviewed, indent=2) + "\n")
        result = {"semantic_changes_verified": len(reviewed), "source_unchanged": True,
                  "diagnostics": str(output), "diagnostic_hashes": {p.name: sha(p) for p in output.iterdir() if p.is_file()},
                  "method": "real original/final production, external Python profiler snapshots at shared helper entry and call report; no function under test mocked"}
    finally:
        assert directory.parent == Path("/tmp") and directory.name.startswith("t052-batch5-reason-source-")
        shutil.rmtree(directory)
    result["scratch_cleaned"] = not directory.exists()
    (HERE / "reason-review.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    execute() if len(sys.argv) > 1 and sys.argv[1] == "_execute" else main()
