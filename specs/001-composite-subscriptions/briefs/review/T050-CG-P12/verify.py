"""T050-CG-P12 production, reference, and 72 independent rule-based mutation verifier."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from variants import EXPECT, SOURCES, variants

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BASE = Path("/home/nojan/.local/state/shopvpn-batch105-20261205")

PACKET = "tests/integration/test_composite_provider_multiitem_request_text.py"
DEPS = [
    "tests/integration/test_composite_selected_card_status.py",
    "tests/integration/test_composite_selected_provider_status.py",
    "tests/integration/test_composite_selected_admin_provider_status.py",
    "tests/integration/test_composite_selected_signed_webhooks.py",
    "tests/integration/test_composite_selected_card_webhooks.py",
    "tests/integration/test_composite_selected_custom_callbacks.py",
    "tests/integration/test_composite_crypto_maintenance.py",
    "tests/integration/test_composite_crypto_admin.py",
    "tests/integration/test_composite_abangateway_maintenance.py",
    "tests/integration/test_composite_abangateway_admin.py",
    "tests/integration/test_composite_blupal_maintenance.py",
    "tests/integration/test_composite_blupal_admin.py",
    "tests/integration/test_composite_noapay_maintenance.py",
    "tests/integration/test_composite_noapay_admin.py",
    "tests/characterization/test_payment_methods_legacy.py",
    "tests/characterization/test_webhook_secret.py",
    "tests/characterization/test_unsupported_surfaces.py",
]
NEW_COUNT = 185
NEW_EXPECTED_FAILS = 74

sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def identity():
    spec = importlib.util.spec_from_file_location(
        "runtime_identity",
        ROOT / "specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py",
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.observe()


def main():
    baseline = [(ROOT / p).read_text() for p in SOURCES]
    v = list(variants(*baseline))
    assert len({n for n, *_ in v}) == len(v), "Duplicate variant names"
    assert len({tuple(t) for _, *t in v}) == len(v), "Duplicate variant sources"
    for name, *texts in v:
        assert texts != baseline, name
        for s in texts:
            ast.parse(s)
    mutant_names = [n for n, *_ in v if n != "reference"]
    assert set(mutant_names) == set(EXPECT), (
        set(mutant_names) - set(EXPECT),
        set(EXPECT) - set(mutant_names),
    )

    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0") + [PACKET]
    pins = {p: sha(ROOT / p) for p in set(paths) if p and Path(p).suffix == ".py" and (ROOT / p).is_file()}
    pins.update({str(p.relative_to(ROOT)): sha(p) for p in HERE.glob("*.py")})
    pins.update({p: sha(ROOT / p) for p in ["requirements.txt", "requirements-dev.txt"]})

    logs = Path(tempfile.mkdtemp(prefix="batch105-P12-campaign-", dir=Path.home() / ".local/state"))
    begin = identity()
    (HERE / "campaign-runtime-begin.json").write_text(json.dumps(begin, indent=2) + "\n")
    assert begin["identity"] == json.loads((BASE / "runtime-baseline.json").read_text())["identity"]

    evidence = {
        "packet": "T050-CG-P12",
        "inputs": pins,
        "interpreter": sys.executable,
        "interpreter_sha256": sha(Path(sys.executable).resolve()),
        "dependencies": subprocess.check_output([sys.executable, "-m", "pip", "freeze", "--all"], text=True),
        "logs": str(logs),
        "records": [],
        "runtime_identity_begin": begin["identity_sha256"],
    }

    try:
        with tempfile.TemporaryDirectory(prefix="batch105-P12-source-") as directory:
            owned = Path(directory)
            scratch = owned / "source"
            scratch.mkdir()
            evidence["scratch"] = str(owned)
            for rel in set(paths):
                p = Path(rel)
                if not rel or p.suffix != ".py" or (
                    len(p.parts) > 1
                    and p.parts[0] not in {"tests", "composite", "panel_providers", "admin_panel", "miniapp"}
                ):
                    continue
                dest = scratch / p
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / p, dest)
            for p in ["miniapp/static", "admin_panel/static"]:
                (scratch / p).mkdir(parents=True, exist_ok=True)

            env = dict(os.environ, PYTHONPATH=str(scratch), PYTHONDONTWRITEBYTECODE="1", PYTHON_DOTENV_DISABLED="1")
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from pathlib import Path; "
                    "from tests._harness.legacy_bot import use_synthetic_bot_settings; use_synthetic_bot_settings(); "
                    "import database, handlers_user, handlers_admin; "
                    "assert all(Path(m.__file__).is_relative_to(Path.cwd()) "
                    "for m in (database, handlers_user, handlers_admin)) "
                    "and (Path.cwd() / 'miniapp/server.py').is_file()",
                ],
                cwd=scratch,
                env=env,
                check=True,
            )

            membership = None
            for name, *texts in [("production", *baseline)] + v:
                for p, s in zip(SOURCES, texts):
                    (scratch / p).write_text(s)
                generated = logs / name
                generated.mkdir()
                for p, s in zip(SOURCES, texts):
                    (generated / p.replace("/", "__")).write_text(s)

                xml = logs / f"{name}.xml"
                if name == "production":
                    targets = [PACKET]
                elif name == "reference":
                    targets = [PACKET, *DEPS]
                else:
                    targets = [t for t, _ in EXPECT[name]]

                cmd = [
                    sys.executable,
                    "-m",
                    "pytest",
                    *targets,
                    "--network=deny",
                    "-q",
                    "--tb=line",
                    "-p",
                    "no:cacheprovider",
                    f"--basetemp={owned}/pytest-state",
                    f"--junitxml={xml}",
                ]
                proc = subprocess.run(cmd, cwd=scratch, env=env, capture_output=True, text=True, timeout=360)
                (logs / f"{name}.log").write_text(proc.stdout + "\n" + proc.stderr)

                tree = ET.parse(xml)
                cases = list(tree.iter("testcase"))
                failed = [c for c in cases if c.find("failure") is not None]
                ids = [c.get("classname") + "::" + c.get("name") for c in cases]
                assert len(ids) == len(set(ids)) and not list(tree.iter("error")) and not list(tree.iter("skipped")), (
                    name,
                    proc.stdout,
                    proc.stderr,
                )

                new_ids = [i for i in ids if "test_composite_provider_multiitem_request_text::" in i]
                failed_ids = [c.get("classname") + "::" + c.get("name") for c in failed]
                messages = [c.find("failure").get("message", "") for c in failed]

                if name == "production":
                    assert len(new_ids) == NEW_COUNT and len(cases) == NEW_COUNT, (name, len(new_ids), len(cases))
                    membership = new_ids
                    assert proc.returncode == 1 and len(failed_ids) == NEW_EXPECTED_FAILS, (
                        name,
                        len(failed_ids),
                        proc.stdout,
                    )
                    assert all(
                        m.startswith(("AssertionError:", "assert ", "Failed: DID NOT RAISE")) for m in messages
                    ), (name, messages)
                    (HERE / "production-failures.json").write_text(json.dumps(dict(zip(failed_ids, messages)), indent=2) + "\n")
                    (HERE / "expected_failures.json").write_text(json.dumps(dict(zip(failed_ids, messages)), indent=2) + "\n")
                elif name == "reference":
                    assert len(new_ids) == NEW_COUNT and new_ids == membership, (name, len(new_ids))
                    assert proc.returncode == 0 and not failed, (name, proc.stdout, proc.stderr)
                else:
                    assert proc.returncode == 1 and failed, (name, proc.stdout, proc.stderr)
                    assert all(
                        m.startswith(("AssertionError:", "assert ", "Failed: DID NOT RAISE"))
                        for m in messages
                    ), (name, messages)
                    for target_nodeid, expected_reason in EXPECT[name]:
                        test_name = target_nodeid.split("::", 1)[1]
                        assert any(
                            i.endswith("::" + test_name) and expected_reason in msg
                            for i, msg in zip(failed_ids, messages)
                        ), (
                            name,
                            target_nodeid,
                            expected_reason,
                            failed_ids,
                            messages,
                        )

                evidence["records"].append(
                    {
                        "name": name,
                        "disposition": "declared_missing_T052" if name == "production" else "passed" if name == "reference" else "killed",
                        "command": cmd,
                        "cwd": str(scratch),
                        "generated_sources_sha256": {p: hashlib.sha256(s.encode()).hexdigest() for p, s in zip(SOURCES, texts)},
                        "test_sha256": sha(scratch / PACKET),
                        "collected_count": len(cases),
                        "failed_count": len(failed_ids),
                        "failed_ids": failed_ids,
                        "failure_messages": messages,
                        "logpath": str(logs / f"{name}.log"),
                        "log_sha256": sha(logs / f"{name}.log"),
                    }
                )
                (HERE / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
                print(name, evidence["records"][-1]["disposition"], len(cases), flush=True)

            assert all(sha(ROOT / p) == h for p, h in pins.items())
        evidence["scratch_cleaned"] = not owned.exists()
    finally:
        end = identity()
        (HERE / "campaign-runtime-end.json").write_text(json.dumps(end, indent=2) + "\n")
        evidence.update(
            runtime_identity_end=end["identity_sha256"],
            runtime_stable=begin["identity"] == end["identity"],
        )
        (HERE / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
        assert evidence["runtime_stable"]


if __name__ == "__main__":
    main()
