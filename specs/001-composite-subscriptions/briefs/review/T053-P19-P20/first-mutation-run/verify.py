"""Run real-code mutations in source-only mktemp scratch, preserving raw diagnostics."""
from pathlib import Path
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

from mutations import SOURCES, variants

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
NEW_TESTS = ["tests/integration/test_composite_t053_p19_ai_admission.py", "tests/integration/test_composite_t053_p20_ai_parent_admission.py"]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    resource.setrlimit(resource.RLIMIT_NOFILE, (1048576, 1048576))
    baseline = {p: (ROOT / p).read_text() for p in SOURCES}
    mutants = list(variants(baseline))
    targets = {t for _, _, selected, _ in mutants for t in selected}
    tests = sorted(t for t in targets if not any(t != other and (t.startswith(other + "[") or t.startswith(other + "::")) for other in targets))
    assert len({x[0] for x in mutants}) == len(mutants)
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    paths += NEW_TESTS
    paths = sorted({p for p in paths if p and Path(p).suffix == ".py" and
                    (len(Path(p).parts) == 1 or Path(p).parts[0] in {"tests", "composite", "panel_providers", "admin_panel", "miniapp"})})
    paths += ["manage.sh"]
    pins = {p: sha(ROOT / p) for p in paths}
    pins.update({str(p.relative_to(ROOT)): sha(p) for p in [HERE / "verify.py", HERE / "mutations.py", HERE / "review-test-nodeids.json", HERE / "mutation-plan.json"]})
    logs = Path(tempfile.mkdtemp(prefix="t053-batch10-mutations-", dir=Path.home() / ".local/state"))
    evidence = {"inputs": pins, "interpreter": sys.executable,
                "interpreter_sha256": sha(Path(sys.executable).resolve()),
                "logs": str(logs), "records": [], "mutations_planned": len(mutants)}
    directory = Path(subprocess.check_output(["mktemp", "-d", "/tmp/t053-batch10-mutation-source-XXXXXXXX"], text=True).strip())
    evidence["scratch"] = str(directory)
    try:
        scratch = directory / "source"
        scratch.mkdir()
        for p in paths:
            dest = scratch / p
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / p, dest)
        for p in ["admin_panel/static", "miniapp/static"]:
            (scratch / p).mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PYTHONPATH=str(scratch), PYTHONDONTWRITEBYTECODE="1", PYTHON_DOTENV_DISABLED="1")
        subprocess.run([sys.executable, "-B", "-c", "from pathlib import Path; from tests._harness.legacy_bot import use_synthetic_bot_settings; use_synthetic_bot_settings(); import miniapp.server, database, composite.identification, handlers_user, ai_support; assert all(Path(m.__file__).is_relative_to(Path.cwd()) for m in (miniapp.server,database,composite.identification,handlers_user,ai_support))"], cwd=scratch, env=env, check=True)

        def run(name, selected):
            command = [sys.executable, "-B", "-m", "pytest", *selected, "--network=deny", "-q",
                       "-p", "no:cacheprovider", "-p", "no:warnings", "--tb=short",
                       f"--junitxml={logs}/{name}.xml", f"--basetemp={directory}/pytest-{name}"]
            with (logs / f"{name}.log").open("w") as stream:
                process = subprocess.run(command, cwd=scratch, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=180)
            tree = ET.parse(logs / f"{name}.xml")
            cases = list(tree.iter("testcase"))
            failures = {c.get("classname") + "::" + c.get("name"): c.find("failure").get("message", "")
                        for c in cases if c.find("failure") is not None}
            assert cases and not list(tree.iter("error")) and not list(tree.iter("skipped")), name
            assert process.returncode in (0, 1), (name, process.returncode)
            invalid = {k: m for k, m in failures.items() if not (
                m.startswith(("AssertionError", "assert ", "Failed: DID NOT RAISE ", "fastapi.exceptions.HTTPException: 403: composite_unsupported")) or
                ("composite_unsupported" in m and m.startswith(("ValueError:", "CustomGatewayPaymentError:", "custom_gateway_payment.CustomGatewayPaymentError:", "card_to_card_payment.CardToCardError:", "CardToCardError:"))))}
            assert not invalid, (name, invalid)
            return {"name": name, "command": command, "exit_code": process.returncode,
                    "cases": len(cases), "failures": failures, "invalids": invalid,
                    "junit_sha256": sha(logs / f"{name}.xml"), "log_sha256": sha(logs / f"{name}.log")}

        for p in SOURCES:
            (scratch / p).write_text(subprocess.check_output(["git", "show", "f5e77f3b08faa0b907e4f336789f7f372890b304:" + p], cwd=ROOT, text=True))
        evidence["prechange"] = run("original-code-new-tests", NEW_TESTS)
        assert evidence["prechange"]["cases"] == 49 and len(evidence["prechange"]["failures"]) == 23
        for p, source in baseline.items():
            (scratch / p).write_text(source)
        evidence["focused"] = []
        for packet in ["P19", "P20"]:
            selected = [row["target"] for row in json.loads((HERE / f"{packet}-targets.json").read_text())]
            focused = run("focused-" + packet, selected)
            evidence["focused"].append(focused)
            assert not focused["failures"], focused
        record = run("unmodified-production", tests)
        evidence["records"].append(record)
        assert not record["failures"], record
        for name, edits, selected, rule in mutants:
            for p, original in baseline.items():
                (scratch / p).write_text(original)
            for path, source in edits.items():
                assert source != baseline[path]
                ast.parse(source)
                (scratch / path).write_text(source)
                assert sha(scratch / path) == hashlib.sha256(source.encode()).hexdigest()
            record = run(name, selected)
            record.update(rule=rule, edits={path: sha(scratch / path) for path in edits},
                          disposition="killed" if record["failures"] else "survived")
            evidence["records"].append(record)
            (HERE / "mutation-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
            print(name, record["disposition"], len(record["failures"]), flush=True)
            assert record["failures"], record
        evidence.update(mutations=len(mutants), killed=len(mutants), survivors=0, invalids=0,
                        baseline_passes=evidence["records"][0]["cases"])
        assert all(sha(ROOT / p) == value for p, value in pins.items())
    finally:
        assert directory.parent == Path("/tmp") and directory.name.startswith("t053-batch10-mutation-source-")
        shutil.rmtree(directory)
        evidence["scratch_cleaned"] = not directory.exists()
        (HERE / "mutation-evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps({k: evidence[k] for k in ["mutations", "killed", "baseline_passes", "survivors", "invalids", "scratch_cleaned", "logs"]}), flush=True)


if __name__ == "__main__":
    main()
