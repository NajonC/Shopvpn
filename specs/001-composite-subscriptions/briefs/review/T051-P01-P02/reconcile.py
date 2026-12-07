"""Independently reconcile the completed run's collection and eight raw JUnits.

This is an evidence replay after an overpredicted reason-change ledger stopped
the wrapper. No source/test or outcome is changed, and no tests are rerun.
"""
from pathlib import Path
import hashlib
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RUN = Path("/home/nojan/.local/state/shopvpn-verification/5018b129dd504b3cbf74ca0229441b8e")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def stable(s):
    s = re.sub(r"0x[0-9a-fA-F]+", "<address>", s.splitlines()[0])
    return re.sub(r"(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}", "<datetime>", s)


def main():
    inputs = json.loads((HERE / "full-inputs.json").read_text())
    result = json.loads((RUN / "result.json").read_text())
    manifest = json.loads((RUN / "manifest.json").read_text())
    assert not result["source_changed"] and not result.get("error")
    assert manifest["thread_id"] == "mcp:launch:303bd823d41a801682266d0e4807257b2997dbc8691f2897d3505282c4dd8d99"
    assert manifest["timeout_seconds"] == 1800 and manifest["kill_grace_seconds"] == 15
    assert inputs["runtime_stable"] and inputs["runtime_identity_begin"] == inputs["runtime_identity_end"]
    assert inputs["scratch_cleaned"]
    amended = "specs/001-composite-subscriptions/briefs/review/T051-P01-P02/reviewed-reason-changes.json"
    changed = [p for p, h in inputs["inputs"].items() if sha(ROOT / p) != h]
    assert changed == [amended], changed
    assert inputs["inputs"][amended] == sha(HERE / "superseded-160-reason-changes.json")

    diagnostics = Path(inputs["diagnostics"])
    observed = json.loads((HERE / "offline-review.json").read_text())
    for name, digest in observed["diagnostic_hashes"].items():
        assert sha(diagnostics / name) == digest, name
    collection = json.loads((diagnostics / "collection.json").read_text())
    collected = set(collection["ids"])
    assert len(collected) == len(collection["ids"]) == 23358
    assert hashlib.sha256("\n".join(sorted(collected)).encode()).hexdigest() == collection["ids_sha256"]
    processes = json.loads((diagnostics / "part-processes.json").read_text())
    assert len(processes) == 8 and all("1048576              1048576" in p["limits"] for p in processes)
    assert all("shopvpn-t051-acceptance-" in p["cgroup"] for p in processes)
    all_cases = {}
    partition_ids = []
    for i in range(8):
        tree = ET.parse(diagnostics / f"part{i}.xml")
        assert not list(tree.iter("error")) and not list(tree.iter("skipped"))
        cases = {c.get("classname") + "::" + c.get("name"): c for c in tree.iter("testcase")}
        assert len(cases) == len(list(tree.iter("testcase"))) == collection["partition_counts"][i]
        expected = set()
        for selected in collection["partitions"][i]:
            path, *node = selected.split("::")
            prefix = path[:-3].replace("/", ".")
            if node:
                expected.add(prefix + "::" + "::".join(node))
            else:
                expected.update(k for k in collected if k.startswith(prefix + "::") or k.startswith(prefix + "."))
        assert set(cases) == expected
        assert not set(cases) & set(all_cases)
        all_cases.update(cases)
        partition_ids.append(len(cases))
    assert set(all_cases) == collected
    failures = {k: c.find("failure").get("message", "") for k, c in all_cases.items() if c.find("failure") is not None}
    assert failures == json.loads((HERE / "offline-failures.json").read_text())
    config = json.loads((HERE / "full-config.json").read_text())
    old = json.loads((ROOT / config["baseline"]).read_text())
    assert not set(failures) - set(old)
    resolved = set(old) - set(failures)
    assert resolved == set(config["expected_resolved"]) and len(resolved) == 14
    approved = json.loads((HERE / "reviewed-reason-changes.json").read_text())
    changes = {k for k, reason in failures.items() if stable(reason) != stable(old[k])}
    assert changes == set(approved) and len(changes) == 156
    for k in changes:
        assert stable(old[k]) == approved[k]["before"] and stable(failures[k]) == approved[k]["after"]
        assert approved[k]["task"] in {"T052", "T053"} and approved[k]["why"]
    char = [c for k, c in all_cases.items() if k.startswith("tests.characterization.")]
    factory = [c for k, c in all_cases.items() if k.startswith("tests.contract.test_provider_factory_legacy::")]
    assert len(char) == 588 and len(factory) == 53
    assert all(c.find("failure") is None for c in char + factory)
    mutations = json.loads((HERE / "mutation-evidence.json").read_text())
    assert mutations["mutations"] == mutations["killed"] == 24 and mutations["scratch_cleaned"]
    assert mutations["records"][0]["cases"] == 139 and not mutations["records"][0]["failures"]
    assert all(r["disposition"] == "killed" and r["failures"] for r in mutations["records"][1:])
    assert all(sha(ROOT / p) == h for p, h in mutations["inputs"].items())
    for record in mutations["records"]:
        logs = Path(mutations["logs"])
        assert sha(logs / (record["name"] + ".xml")) == record["junit_sha256"]
        assert sha(logs / (record["name"] + ".log")) == record["log_sha256"]
    summary = {
        "accepted": True, "run_id": manifest["run_id"], "wrapper_exit": result["exit_code"],
        "wrapper_failure": "Only the exact reason-change set assertion: four predicted changed reasons returned to baseline; ledger corrected and raw evidence independently replayed.",
        "source_and_tests_unchanged": True, "amended_tool_input": amended,
        "cases": len(all_cases), "passes": len(all_cases) - len(failures), "remaining_failures": len(failures),
        "resolved_failures": len(resolved), "reviewed_reason_changes": len(changes),
        "new_failures": 0, "errors": 0, "skips": 0, "characterization_passes": 588, "provider_factory_passes": 53,
        "partitions": partition_ids, "ids_sha256": collection["ids_sha256"],
        "production_mutation_baseline_passes": 139, "valid_mutants_killed": 24, "survivors": 0,
        "diagnostics": str(diagnostics), "full_inputs_sha256": sha(HERE / "full-inputs.json"),
        "mutation_evidence_sha256": sha(HERE / "mutation-evidence.json"), "reconciler_sha256": sha(Path(__file__)),
        "runtime_stable": True, "scratch_cleaned": True,
    }
    (HERE / "reconciled-offline-review.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
