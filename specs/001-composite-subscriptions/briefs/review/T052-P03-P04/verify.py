"""Source-only offline production mutation campaign for T052 Batch 2 (P03 + P04)."""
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
    "tests/integration/test_composite_t052_p03_database_boundaries.py",
    "tests/integration/test_composite_t052_p04_payment_engines.py",
    "tests/integration/test_composite_direct_stock_database.py",
    "tests/integration/test_composite_pending_order_receipt.py",
    "tests/integration/test_composite_selected_request_sql.py",
    "tests/integration/test_composite_selected_extra_request_sql.py",
    "tests/integration/test_composite_hardening_toctou_diagnostics_referral.py::test_p14_extra_gateway_sql_diagnostics",
    "tests/integration/test_composite_extra_open_admission.py::test_open_composite_admission",
    "tests/integration/test_composite_extra_housekeeping_alias_poll_failure_guards.py::test_housekeeping_composite_alias",
    "tests/integration/test_composite_extra_cancel_alias_guards.py::test_direct_cancel_stock",
    "tests/integration/test_composite_gateway_renewal_guards.py::test_composite_renewal_refused_before_claim",
    "tests/integration/test_composite_extra_custom_fulfillment_guards.py::test_composite_custom_refused_before_effects",
    "tests/integration/test_composite_t052_identification_and_delivery_origin.py",
    "tests/integration/test_composite_reseller_settlement_later.py::test_settlement_later[nonfixed-extra]",
    "tests/integration/test_composite_reseller_direct_gateway.py",
    "tests/characterization/test_payment_methods_legacy.py",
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
    logs = Path(tempfile.mkdtemp(prefix="t052-batch2-mutations-", dir=Path.home() / ".local/state"))
    evidence = {
        "inputs": pins,
        "interpreter": sys.executable,
        "interpreter_sha256": sha(Path(sys.executable).resolve()),
        "dependencies": subprocess.check_output([sys.executable, "-m", "pip", "freeze", "--all"], text=True),
        "logs": str(logs),
        "records": [],
    }
    try:
        with tempfile.TemporaryDirectory(prefix="t052-batch2-mutation-source-") as directory:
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
                    "import database, composite.identification, abangateway_payment, blupal_payment, noapay_payment, crypto_payment, card_to_card_payment; "
                    "mods = (database, composite.identification, abangateway_payment, blupal_payment, noapay_payment, crypto_payment, card_to_card_payment); "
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
                                    "ValueError:" in message
                                    or "AbanGatewayPaymentError:" in message
                                    or "BluPalPaymentError:" in message
                                    or "NoapayPaymentError:" in message
                                    or "CryptoPaymentError:" in message
                                    or "CardToCardError:" in message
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
