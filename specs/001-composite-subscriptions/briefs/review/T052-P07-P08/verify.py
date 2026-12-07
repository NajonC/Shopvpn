"""Source-only offline production mutation campaign for T052 Batch 4 (P07 + P08)."""
from pathlib import Path
from contextlib import contextmanager
import ast
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from mutations import SOURCES, variants, baseline_targets

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PRECHANGE_TESTS = [
    "tests/integration/test_composite_t052_p07_p08_admin_origins.py",
    "tests/integration/test_composite_t052_p07_reseller_continuations.py",
    "tests/integration/test_composite_t052_p08_web_delivery.py",
    "tests/integration/test_composite_t052_p08_web_management.py",
    "tests/integration/test_composite_web_admin_stock_alerts.py::test_composite_web_admin_stock_refuses_before_alert_and_claim",
]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()



@contextmanager
def owned_source_scratch(prefix):
    directory = subprocess.check_output(["mktemp", "-d", "/tmp/" + prefix + "XXXXXXXX"], text=True).strip()
    try:
        yield directory
    finally:
        assert Path(directory).parent == Path("/tmp") and Path(directory).name.startswith(prefix)
        shutil.rmtree(directory)


def main():
    resource.setrlimit(resource.RLIMIT_NOFILE, (1048576, 1048576))
    baseline = {p: (ROOT / p).read_text() for p in SOURCES}
    mutants = list(variants(baseline))
    prior = json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else None
    completed = {}
    if prior is not None:
        assert prior["records"][0]["exit_code"] == 0 and not prior["records"][0]["failures"]
        assert not Path(prior["scratch"]).exists()
        for p, digest in prior["inputs"].items():
            if p not in {str((HERE / n).relative_to(ROOT)) for n in ["verify.py", "mutations.py"]}:
                assert sha(ROOT / p) == digest, p
        for record in prior["records"][1:]:
            assert record["disposition"] == "killed" and record["failures"]
            directory = Path(prior["logs"])
            assert sha(directory / (record["name"] + ".xml")) == record["junit_sha256"]
            assert sha(directory / (record["name"] + ".log")) == record["log_sha256"]
            completed[record["name"]] = record | {"diagnostics": prior["logs"], "reused_from": "0105960e1ad9417fb5f6fb43a169847d"}

    targets = {t for _, _, _, tests in mutants for t in tests} | {"tests/integration/test_composite_admin_stock_alerts.py", "tests/integration/test_composite_miniapp_gets_and_reverse_delete.py::test_admin_user_config_delete_reverse_controls", "tests/integration/test_composite_miniapp_paid_stock_alerts.py::test_paid_stock_alert_faults"}
    TESTS = sorted(t for t in targets if "::" not in t or t.split("::")[0] not in targets)
    assert len({m[0] for m in mutants}) == len(mutants)
    for name, path, source, targets in mutants:
        assert source != baseline[path], name
        ast.parse(source)
        assert targets, name

    paths = [p for p in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0") if p]
    paths += [*SOURCES, *(t.split("::")[0] for t in TESTS + PRECHANGE_TESTS)]
    paths = sorted({
        p for p in paths
        if Path(p).suffix == ".py"
        and (len(Path(p).parts) == 1 or Path(p).parts[0] in {"tests", "composite", "panel_providers", "admin_panel", "miniapp"})
    })
    paths += ["manage.sh"]
    pins = {p: sha(ROOT / p) for p in paths}
    pins.update({str(p.relative_to(ROOT)): sha(p) for p in [HERE / "verify.py", HERE / "mutations.py"]})
    logs = Path(tempfile.mkdtemp(prefix="t052-batch4-mutations-", dir=Path.home() / ".local/state"))
    evidence = {
        "inputs": pins,
        "interpreter": sys.executable,
        "interpreter_sha256": sha(Path(sys.executable).resolve()),
        "dependencies": subprocess.check_output([sys.executable, "-m", "pip", "freeze", "--all"], text=True),
        "logs": str(logs),
        "records": [],
    }
    try:
        with owned_source_scratch("t052-batch4-mutation-source-") as directory:
            scratch = Path(directory) / "source"
            scratch.mkdir()
            evidence["scratch"] = directory
            for p in paths:
                dest = scratch / p
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / p, dest)
            for p in ["admin_panel/static", "miniapp/static"]:
                (scratch / p).mkdir(parents=True, exist_ok=True)
            env = dict(os.environ, PYTHONPATH=str(scratch), PYTHONDONTWRITEBYTECODE="1", PYTHON_DOTENV_DISABLED="1")
            subprocess.run(
                [
                    sys.executable, "-B", "-c",
                    "from pathlib import Path; "
                    "from tests._harness.legacy_bot import use_synthetic_bot_settings; use_synthetic_bot_settings(); "
                    "import handlers_admin, admin_panel.config_delivery_web, composite.identification; "
                    "mods = (handlers_admin, admin_panel.config_delivery_web, composite.identification); "
                    "assert all(Path(m.__file__).is_relative_to(Path.cwd()) for m in mods)",
                ],
                cwd=scratch, env=env, check=True,
            )

            def run(name, targets):
                command = [
                    sys.executable, "-B", "-m", "pytest", *targets,
                    "--network=deny", "-q", "-p", "no:cacheprovider", "-p", "no:warnings",
                    "--tb=short", f"--junitxml={logs}/{name}.xml",
                    f"--basetemp={Path(directory)}/pytest-{name}",
                ]
                with (logs / f"{name}.log").open("w") as stream:
                    process = subprocess.run(command, cwd=scratch, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=180)
                tree = ET.parse(logs / f"{name}.xml")
                cases = list(tree.iter("testcase"))
                failures = {
                    c.get("classname") + "::" + c.get("name"): c.find("failure").get("message", "")
                    for c in cases if c.find("failure") is not None
                }
                assert cases and not list(tree.iter("error")) and not list(tree.iter("skipped")), name
                assert process.returncode in (0, 1), (name, process.returncode)
                for case in cases:
                    failure = case.find("failure")
                    if failure is not None:
                        message = failure.get("message", "")
                        body = failure.text or ""
                        valid = (
                            message.startswith("AssertionError")
                            or (message.startswith("assert ") and "\nE   assert " in body)
                            or (message.startswith("Failed: DID NOT RAISE ") and "Failed: DID NOT RAISE " in body)
                            or (
                                (
                                    "ExtraGatewayError:" in message
                                    or "ValueError:" in message
                                )
                                and "composite" in message.lower()
                            )
                        )
                        assert valid, (name, case.get("name"), message)
                return {
                    "name": name,
                    "command": command,
                    "exit_code": process.returncode,
                    "cases": len(cases),
                    "failures": failures,
                    "junit_sha256": sha(logs / f"{name}.xml"),
                    "log_sha256": sha(logs / f"{name}.log"),
                }

            if prior is None:
                for p in SOURCES:
                    (scratch / p).write_text(subprocess.check_output(["git", "show", "HEAD:" + p], cwd=ROOT, text=True))
                record = run("prepacket-review-added-tests", PRECHANGE_TESTS)
                evidence["prechange"] = record
                assert record["cases"] == 188 and len(record["failures"]) == 106, record
                for p, content in baseline.items():
                    (scratch / p).write_text(content)
            else:
                evidence["prechange"] = prior["prechange"] | {"diagnostics": prior["logs"], "reused_from": "0105960e1ad9417fb5f6fb43a169847d"}
                evidence["prior_prefix"] = {"path": str(Path(sys.argv[1]).resolve()), "sha256": sha(Path(sys.argv[1])), "valid_kills": len(completed)}
            record = run("unmodified-production", TESTS)
            evidence["records"].append(record)
            assert not record["failures"], record
            for name, path, source, targets in mutants:
                if name in completed:
                    record = completed[name]
                    assert record["source_sha256"] == hashlib.sha256(source.encode()).hexdigest(), name
                    command = record["command"]
                    assert command[4:command.index("--network=deny")] == targets, name
                    evidence["records"].append(record)
                    continue
                for p, content in baseline.items():
                    (scratch / p).write_text(content)
                (scratch / path).write_text(source)
                record = run(name, targets)
                record.update({
                    "diagnostics": str(logs),
                    "path": path,
                    "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                    "disposition": "killed" if record["failures"] else "survived",
                })
                evidence["records"].append(record)
                (HERE / "mutation-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
                print(name, record["disposition"], len(record["failures"]), flush=True)
                assert record["failures"], record
            evidence["mutations"] = len(mutants)
            evidence["killed"] = len(mutants)
            assert all(sha(ROOT / p) == h for p, h in pins.items())
        evidence["scratch_cleaned"] = not Path(directory).exists()
    finally:
        (HERE / "mutation-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps({k: evidence[k] for k in ["mutations", "killed", "scratch_cleaned", "logs"]}), flush=True)


if __name__ == "__main__":
    main()
