"""Complete five-suite source-only 8-partition offline execution for T053 P19/P20 combined final tree."""
from pathlib import Path
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BASE = Path("/home/nojan/.local/state/shopvpn-t053-batch10")
PARTITIONS = 8
SUITES = [
    "tests/characterization",
    "tests/unit",
    "tests/contract",
    "tests/integration",
    "tests/acceptance",
]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def runtime():
    spec = importlib.util.spec_from_file_location(
        "runtime_identity",
        ROOT / "specs/001-composite-subscriptions/briefs/review/T050-R-P32/runtime-current/runtime_identity.py",
    )
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.observe()


def stable(s):
    s = re.sub(r"0x[0-9a-fA-F]+", "<address>", s.splitlines()[0])
    return re.sub(r"(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}", "<datetime>", s)


class Collection:
    def __init__(self, output):
        self.output = output

    def pytest_collection_finish(self, session):
        ids = []
        files = {}
        nodes = {}
        for item in session.items:
            parts = item.nodeid.split("::")
            key = parts[0][:-3].replace("/", ".")
            if len(parts) > 2:
                key += "." + ".".join(parts[1:-1])
            identity = key + "::" + parts[-1]
            ids.append(identity)
            files.setdefault(parts[0], []).append(identity)
            nodes.setdefault(parts[0], []).append(item.nodeid)
        assert len(ids) == len(set(ids))
        groups = [[] for _ in range(PARTITIONS)]
        counts = [0] * PARTITIONS
        migration = "tests/integration/test_migrations.py"
        for i, node in enumerate(nodes[migration]):
            group = i % PARTITIONS
            groups[group].append(node)
            counts[group] += 1
        for f in sorted((f for f in files if f != migration), key=lambda f: (-len(files[f]), f)):
            i = counts.index(min(counts))
            groups[i].append(f)
            counts[i] += len(files[f])
        self.output.write_text(
            json.dumps(
                {
                    "ids": sorted(ids),
                    "ids_sha256": hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest(),
                    "partitions": groups,
                    "partition_counts": counts,
                },
                indent=2,
            )
        )


def execute():
    import contextlib
    import pytest

    output = Path(sys.argv[2])
    output.mkdir(parents=True, exist_ok=True)
    with (output / "collection.log").open("w") as stream:
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            code = pytest.main(
                [
                    *SUITES,
                    "--network=deny",
                    "--collect-only",
                    "-q",
                    "-p",
                    "no:cacheprovider",
                    f"--basetemp={ROOT.parent}/pytest-collection",
                ],
                plugins=[Collection(output / "collection.json")],
            )
    assert code == 0, code
    layout = json.loads((output / "collection.json").read_text())
    procs = []
    streams = []
    commands = []
    for i, paths in enumerate(layout["partitions"]):
        argfile = output / f"part{i}.args"
        argfile.write_text("\n".join(paths) + "\n")
        command = [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "@" + str(argfile),
            "--network=deny",
            "-q",
            "-p",
            "no:warnings",
            "-p",
            "no:cacheprovider",
            "--tb=no",
            "--no-summary",
            f"--basetemp={ROOT.parent}/pytest-state-{i}",
            f"--junitxml={output}/part{i}.xml",
        ]
        commands.append(command)
        stream = (output / f"part{i}.log").open("w")
        streams.append(stream)
        procs.append(subprocess.Popen(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT))

    process_records = []
    for i, p in enumerate(procs):
        process_records.append(
            {
                "partition": i,
                "pid": p.pid,
                "limits": Path(f"/proc/{p.pid}/limits").read_text(),
                "cgroup": Path(f"/proc/{p.pid}/cgroup").read_text(),
            }
        )
    (output / "part-processes.json").write_text(json.dumps(process_records, indent=2))
    assert all("1048576              1048576" in x["limits"] for x in process_records), process_records
    codes = [p.wait() for p in procs]
    for s in streams:
        s.close()
    assert all(c in (0, 1) for c in codes), codes

    cases = []
    for i in range(PARTITIONS):
        t = ET.parse(output / f"part{i}.xml")
        assert not list(t.iter("error")) and not list(t.iter("skipped"))
        cases += list(t.iter("testcase"))
    ids = [c.get("classname") + "::" + c.get("name") for c in cases]
    assert len(ids) == len(set(ids)) and sorted(ids) == layout["ids"]

    config = json.loads((HERE / "full-config.json").read_text())
    assert len(cases) == config["prior_collection_count"] + config["expected_new_count"], (
        len(cases),
        config["prior_collection_count"] + config["expected_new_count"],
    )

    fail = {
        c.get("classname") + "::" + c.get("name"): c.find("failure").get("message", "")
        for c in cases
        if c.find("failure") is not None
    }
    old = json.loads((ROOT / config["baseline"]).read_text())
    resolved = {k: old[k] for k in sorted(set(old) - set(fail))}
    unexpected = {k: fail[k] for k in sorted(set(fail) - set(old))}
    mismatches = {
        k: {"before": old[k], "after": fail[k]}
        for k in sorted(set(fail) & set(old)) if stable(fail[k]) != stable(old[k])
    }

    char = [c for c in cases if c.get("classname").startswith("tests.characterization.")]
    factory = [c for c in cases if c.get("classname") == "tests.contract.test_provider_factory_legacy"]
    assert len(char) == 588 and len(factory) == 53 and all(c.find("failure") is None for c in char + factory)

    result = {
        "cases": len(cases),
        "passes": len(cases) - len(fail),
        "declared_failures": len(fail),
        "resolved_failures": len(resolved),
        "unexpected_failures": unexpected,
        "changed_declared_failures": mismatches,
        "ids_sha256": layout["ids_sha256"],
        "characterization_passes": len(char),
        "provider_factory_passes": len(factory),
        "errors": 0,
        "skips": 0,
        "stable_reason_mismatches": mismatches,
        "commands": commands,
        "cwd": str(ROOT),
        "exit_codes": codes,
        "diagnostic_hashes": {p.name: sha(p) for p in output.iterdir() if p.is_file()},
    }
    (output / "offline-failures.json").write_text(json.dumps(fail, indent=2) + "\n")
    (output / "offline-review.json").write_text(json.dumps(result, indent=2) + "\n")
    (output / "resolved-failures.json").write_text(json.dumps(resolved, indent=2) + "\n")
    (output / "changed-failures.json").write_text(json.dumps(mismatches, indent=2) + "\n")
    print(json.dumps({
        k: v for k, v in result.items()
        if k not in {"commands", "diagnostic_hashes", "stable_reason_mismatches", "changed_declared_failures", "unexpected_failures"}
    } | {"changed_reason_count": len(mismatches), "unexpected_count": len(unexpected)}), flush=True)
    assert not unexpected, unexpected
    assert not fail and not mismatches, (fail, mismatches)
    assert config["independent_reason_review_required"] is True
    missing_req = sorted(set(config["required_resolved"]) - set(resolved))
    assert not missing_req, missing_req



@contextmanager
def owned_source_scratch(prefix):
    directory = subprocess.check_output(["mktemp", "-d", "/tmp/" + prefix + "XXXXXXXX"], text=True).strip()
    try:
        yield directory
    finally:
        assert Path(directory).parent == Path("/tmp") and Path(directory).name.startswith(prefix)
        shutil.rmtree(directory)


def main():
    import resource
    resource.setrlimit(resource.RLIMIT_NOFILE, (1048576, 1048576))
    begin = runtime()
    (HERE / "full-runtime-begin.json").write_text(json.dumps(begin, indent=2) + "\n")
    assert begin["identity"] == json.loads((HERE / "runtime-baseline-batch5.json").read_text())["identity"]

    config = json.loads((HERE / "full-config.json").read_text())
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0") + config["extra_files"]
    paths = [
        p
        for p in set(paths)
        if p
        and (
            (ROOT / p).suffix == ".py"
            and (
                len(Path(p).parts) == 1
                or Path(p).parts[0] in {"tests", "composite", "panel_providers", "admin_panel", "miniapp"}
            )
        )
    ]
    paths += config["support_files"] + [
        str((HERE / n).relative_to(ROOT)) for n in ["full.py", "full-config.json"]
    ]
    pins = {p: sha(ROOT / p) for p in sorted(set(paths))}
    deps = subprocess.check_output([sys.executable, "-m", "pip", "freeze", "--all"], text=True)
    output = Path(tempfile.mkdtemp(prefix="t053-batch10-offline-evidence-", dir=Path.home() / ".local/state"))
    record = {
        "source_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "inputs": pins,
        "interpreter": sys.executable,
        "interpreter_sha256": sha(Path(sys.executable).resolve()),
        "dependencies": deps,
        "diagnostics": str(output),
    }
    (HERE / "full-inputs.json").write_text(json.dumps(record, indent=2) + "\n")

    with owned_source_scratch("t053-batch10-full-source-") as directory:
        scratch = Path(directory) / "source"
        scratch.mkdir()
        record["scratch"] = str(Path(directory))
        for p in pins:
            target = scratch / p
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / p, target)
        for p in ["admin_panel/static", "miniapp/static"]:
            (scratch / p).mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PYTHONPATH=str(scratch), PYTHONDONTWRITEBYTECODE="1", PYTHON_DOTENV_DISABLED="1")
        command = [sys.executable, "-B", str(scratch / HERE.relative_to(ROOT) / "full.py"), "_execute", str(output)]
        record["command"] = command
        record["cwd"] = str(scratch)
        (HERE / "full-inputs.json").write_text(json.dumps(record, indent=2) + "\n")
        completed = subprocess.run(command, cwd=scratch, env=env)
        assert all(sha(ROOT / p) == v for p, v in pins.items())
        for n in ["offline-review.json", "offline-failures.json", "resolved-failures.json", "changed-failures.json"]:
            if (output / n).exists():
                (HERE / n).write_bytes((output / n).read_bytes())

    end = runtime()
    (HERE / "full-runtime-end.json").write_text(json.dumps(end, indent=2) + "\n")
    assert begin["identity"] == end["identity"]
    record["runtime_identity_begin"] = begin["identity_sha256"]
    record["runtime_identity_end"] = end["identity_sha256"]
    record["runtime_stable"] = True
    record["scratch_cleaned"] = not Path(directory).exists()
    (HERE / "full-inputs.json").write_text(json.dumps(record, indent=2) + "\n")
    assert completed.returncode == 0, completed.returncode


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "_execute":
        execute()
    else:
        main()
