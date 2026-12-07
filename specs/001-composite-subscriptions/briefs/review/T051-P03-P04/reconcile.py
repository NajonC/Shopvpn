"""Independent raw-result reconciliation for the accepted T051 batch2 tree.

No tests rerun. Collection, all eight disjoint JUnits, failure identities/reasons,
source/tool pins, runtime and mutation diagnostics are checked independently.
"""
from pathlib import Path
import collections
import hashlib
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RUN = Path("/home/nojan/.local/state/shopvpn-verification/7b486772c5114c9d8c98f471e37c91b8")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def stable(s):
    s = re.sub(r"0x[0-9a-fA-F]+", "<address>", s.splitlines()[0])
    return re.sub(r"(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}", "<datetime>", s)


def main():
    manifest = json.loads((RUN / "manifest.json").read_text())
    result = json.loads((RUN / "result.json").read_text())
    assert result["outcome"] == "passed" and result["exit_code"] == 0
    assert not result["source_changed"] and not result.get("error")
    assert manifest["thread_id"] == "mcp:launch:5b5db7601957b6681abfc30bec875fd6a9b2b6e83568517078e89486c38ba94a"
    assert manifest["timeout_seconds"] == 1800 and manifest["kill_grace_seconds"] == 15
    assert all(sha(Path(p)) == h for p, h in manifest["source"]["files_sha256"].items())
    inputs = json.loads((HERE / "full-inputs.json").read_text())
    assert all(sha(ROOT / p) == h for p, h in inputs["inputs"].items())
    assert inputs["runtime_stable"] and inputs["runtime_identity_begin"] == inputs["runtime_identity_end"]
    assert inputs["scratch_cleaned"] and not Path(inputs["scratch"]).exists()
    diagnostics = Path(inputs["diagnostics"])
    observed = json.loads((HERE / "offline-review.json").read_text())
    assert all(sha(diagnostics / p) == h for p, h in observed["diagnostic_hashes"].items())
    collection = json.loads((diagnostics / "collection.json").read_text())
    collected = set(collection["ids"])
    assert len(collected) == len(collection["ids"]) == 23408
    assert hashlib.sha256("\n".join(sorted(collected)).encode()).hexdigest() == collection["ids_sha256"]
    processes = json.loads((diagnostics / "part-processes.json").read_text())
    assert len(processes) == 8 and all("1048576              1048576" in p["limits"] for p in processes)
    assert all("shopvpn-t051-acceptance-" in p["cgroup"] for p in processes)
    all_cases = {}
    partitions = []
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
        assert set(cases) == expected and not set(cases) & set(all_cases)
        all_cases.update(cases)
        partitions.append(len(cases))
    assert set(all_cases) == collected
    failures = {k: c.find("failure").get("message", "") for k, c in all_cases.items() if c.find("failure") is not None}
    assert failures == json.loads((HERE / "offline-failures.json").read_text())
    config = json.loads((HERE / "full-config.json").read_text())
    old = json.loads((ROOT / config["baseline"]).read_text())
    assert not set(failures) - set(old)
    resolved = set(old) - set(failures)
    assert resolved == set(config["expected_resolved"]) and len(resolved) == 116
    approved = json.loads((HERE / "reviewed-reason-changes.json").read_text())
    changes = {k for k, reason in failures.items() if stable(reason) != stable(old[k])}
    assert changes == set(approved) and len(changes) == 22
    for k in changes:
        assert stable(old[k]) == approved[k]["before"] and stable(failures[k]) == approved[k]["after"]
        assert approved[k]["task"] == "T052" and approved[k]["why"]
    previous_map = json.loads((HERE.with_name("T051-P01-P02") / "remaining-task-map.json").read_text())
    remaining_map = {k: previous_map[k] for k in failures}
    assert all("T051" not in v for v in remaining_map.values())
    counts = collections.Counter("/".join(v) for v in remaining_map.values())
    assert dict(counts) == {"T052": 3876, "T053": 1574, "T052/T053": 407}
    (HERE / "remaining-task-map.json").write_text(json.dumps(remaining_map, indent=2) + "\n")
    resolved_map = {k: {"task": "T051", "packet": "P04" if "stock" in k or "connect" in k.split("::")[1] else "P03", "why": "Production worker/helper now resolves explicit row, typed product and current-owner origin markers and refuses before its first legacy effect; ordinary and transferred controls retained."} for k in sorted(resolved)}
    (HERE / "resolved-task-map.json").write_text(json.dumps(resolved_map, indent=2) + "\n")
    char = [c for k, c in all_cases.items() if k.startswith("tests.characterization.")]
    factory = [c for k, c in all_cases.items() if k.startswith("tests.contract.test_provider_factory_legacy::")]
    new = [c for k, c in all_cases.items() if k.startswith(("tests.integration.test_composite_native_transfer_workers::", "tests.integration.test_composite_stock_lookup_faults::"))]
    assert len(char) == 588 and len(factory) == 53 and len(new) == 50
    assert all(c.find("failure") is None for c in char + factory + new)
    mutations = json.loads((HERE / "mutation-evidence.json").read_text())
    assert mutations["mutations"] == mutations["killed"] == 32
    assert mutations["scratch_cleaned"] and not Path(mutations["scratch"]).exists()
    assert mutations["records"][0]["cases"] == 434 and not mutations["records"][0]["failures"]
    assert len(mutations["records"]) == 33
    assert all(r["disposition"] == "killed" and r["failures"] for r in mutations["records"][1:])
    assert all(sha(ROOT / p) == h for p, h in mutations["inputs"].items())
    for record in mutations["records"]:
        logs = Path(mutations["logs"])
        assert sha(logs / (record["name"] + ".xml")) == record["junit_sha256"]
        assert sha(logs / (record["name"] + ".log")) == record["log_sha256"]
    summary = {
        "accepted": True, "run_id": manifest["run_id"], "wrapper_exit": 0,
        "source_and_tests_unchanged": True, "cases": len(all_cases),
        "passes": len(all_cases) - len(failures), "remaining_failures": len(failures),
        "resolved_failures": len(resolved), "resolved_by_packet": dict(collections.Counter(v["packet"] for v in resolved_map.values())),
        "reviewed_reason_changes": len(changes), "new_tests": len(new),
        "new_failures": 0, "errors": 0, "skips": 0,
        "characterization_passes": 588, "provider_factory_passes": 53,
        "partitions": partitions, "ids_sha256": collection["ids_sha256"],
        "production_mutation_baseline_passes": 434, "valid_mutants_killed": 32,
        "survivors": 0, "invalid_mutations": 0, "remaining_by_task": dict(counts),
        "diagnostics": str(diagnostics), "full_inputs_sha256": sha(HERE / "full-inputs.json"),
        "mutation_evidence_sha256": sha(HERE / "mutation-evidence.json"),
        "reconciler_sha256": sha(Path(__file__)), "runtime_stable": True,
        "scratch_cleaned": True,
    }
    (HERE / "reconciled-offline-review.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
