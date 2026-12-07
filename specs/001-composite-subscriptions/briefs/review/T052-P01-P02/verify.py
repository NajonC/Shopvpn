"""Source-only offline production mutation campaign for T052 P01/P02."""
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
TESTS = [
    "tests/integration/test_composite_t052_identification_and_delivery_origin.py",
    "tests/integration/test_composite_identification.py",
    "tests/integration/test_composite_direct_renewal_identification.py",
    "tests/integration/test_composite_delivery_guards.py",
    "tests/integration/test_composite_typed_order_receipt_delivery.py::test_deliver_config_to_user_typed_associations_composite_refused",
    "tests/integration/test_composite_typed_order_receipt_delivery.py::test_deliver_config_to_user_typed_collision_missing_and_premigration_controls",
    "tests/integration/test_composite_direct_guards.py",
    "tests/integration/test_composite_reseller_provision_guards.py",
    "tests/integration/test_composite_reseller_supply_native_guards.py::test_reseller_auto_provision_fixed_main_db_composite_refused",
    "tests/integration/test_composite_reseller_supply_native_guards.py::test_reseller_auto_provision_fixed_main_db_legacy_and_premigration_controls",
    "tests/characterization/test_direct_provision.py",
    "tests/characterization/test_unsupported_surfaces.py::test_auto_config_fixed_product_supply_crashes_on_a_store_product_row",
    "tests/integration/test_composite_card_expiry_finding3.py",
    "tests/integration/test_composite_card_expiry_sql_guards.py",
    "tests/integration/test_composite_crypto_maintenance.py",
    "tests/integration/test_composite_abangateway_maintenance.py",
    "tests/integration/test_composite_blupal_maintenance.py",
    "tests/integration/test_composite_noapay_maintenance.py",
    "tests/integration/test_composite_hardening_toctou_diagnostics_referral.py::test_p14_provider_bulk_toctou",
]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    resource.setrlimit(resource.RLIMIT_NOFILE, (1048576, 1048576))
    baseline = {p: (ROOT / p).read_text() for p in SOURCES}
    mutants = list(variants(baseline))
    assert len({m[0] for m in mutants}) == len(mutants)
    for name, path, source, targets in mutants:
        assert source != baseline[path], name
        ast.parse(source)
        assert targets, name

    paths = [p for p in subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0") if p]
    paths += [*SOURCES, *(t.split("::")[0] for t in TESTS)]
    paths = sorted({
        p for p in paths
        if Path(p).suffix == ".py"
        and (len(Path(p).parts) == 1 or Path(p).parts[0] in {"tests", "composite", "panel_providers", "admin_panel", "miniapp"})
    })
    pins = {p: sha(ROOT / p) for p in paths}
    pins.update({str(p.relative_to(ROOT)): sha(p) for p in [HERE / "verify.py", HERE / "mutations.py"]})
    logs = Path(tempfile.mkdtemp(prefix="t052-batch1-mutations-", dir=Path.home() / ".local/state"))
    evidence = {
        "inputs": pins,
        "interpreter": sys.executable,
        "interpreter_sha256": sha(Path(sys.executable).resolve()),
        "dependencies": subprocess.check_output([sys.executable, "-m", "pip", "freeze", "--all"], text=True),
        "logs": str(logs),
        "records": [],
    }
    try:
        with tempfile.TemporaryDirectory(prefix="t052-batch1-mutation-source-") as directory:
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
                    "import database, config_delivery, direct_panel_provision, reseller_auto_provision, composite.identification; "
                    "assert all(Path(m.__file__).is_relative_to(Path.cwd()) for m in (database, config_delivery, direct_panel_provision, reseller_auto_provision, composite.identification))",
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
                                    "ValueError:" in message
                                    or "ProvisionError:" in message
                                    or "RenewalError:" in message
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

            record = run("unmodified-production", TESTS)
            evidence["records"].append(record)
            assert not record["failures"], record
            for name, path, source, targets in mutants:
                for p, content in baseline.items():
                    (scratch / p).write_text(content)
                (scratch / path).write_text(source)
                record = run(name, targets)
                record.update({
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
