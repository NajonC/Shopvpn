"""Independent raw-result reconciliation for the accepted T052 batch 1 (P01+P02) tree.

No tests rerun. Collection, all eight disjoint raw JUnits, failure identities/reasons,
source/tool pins, runtime identity, and mutation diagnostics are independently replayed.
"""
from pathlib import Path
import collections
import hashlib
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RUN = Path("/home/nojan/.local/state/shopvpn-verification/f887140418a649e6aba3fc8179244213")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def stable(s: str) -> str:
    s = re.sub(r"0x[0-9a-fA-F]+", "<address>", s.splitlines()[0])
    return re.sub(r"(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}", "<datetime>", s)


def main():
    manifest = json.loads((RUN / "manifest.json").read_text())
    result = json.loads((RUN / "result.json").read_text())
    assert result["outcome"] == "passed" and result["exit_code"] == 0
    assert not result["source_changed"] and not result.get("error")
    assert manifest["thread_id"] == "mcp:launch:8e5befe8bda3a2ccf566b9289502177c8db2e068e46c08a6a12fa6a7784fc70b"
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
    assert len(collected) == len(collection["ids"]) == 23476
    assert hashlib.sha256("\n".join(sorted(collected)).encode()).hexdigest() == collection["ids_sha256"]

    processes = json.loads((diagnostics / "part-processes.json").read_text())
    assert len(processes) == 8 and all("1048576              1048576" in p["limits"] for p in processes)
    assert all("shopvpn-t052-acceptance-" in p["cgroup"] for p in processes)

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
        assert set(cases) == expected and not (set(cases) & set(all_cases))
        all_cases.update(cases)
        partitions.append(len(cases))
    assert set(all_cases) == collected

    failures = {k: c.find("failure").get("message", "") for k, c in all_cases.items() if c.find("failure") is not None}
    assert failures == json.loads((HERE / "offline-failures.json").read_text())

    config = json.loads((HERE / "full-config.json").read_text())
    old = json.loads((ROOT / config["baseline"]).read_text())
    assert not (set(failures) - set(old))
    resolved = set(old) - set(failures)
    assert set(config["required_resolved"]) <= resolved
    assert len(resolved) == 147

    approved = json.loads((HERE / "reviewed-reason-changes.json").read_text())
    changes = {k for k, reason in failures.items() if stable(reason) != stable(old[k])}
    assert changes == set(approved) and len(changes) == 144
    for k in changes:
        assert stable(old[k]) == approved[k]["before"] and stable(failures[k]) == approved[k]["after"]
        assert approved[k]["task"] == "T052" and approved[k]["why"]

    previous_map = json.loads((HERE.with_name("T051-P03-P04") / "remaining-task-map.json").read_text())
    remaining_map = {k: previous_map[k] for k in sorted(failures)}
    assert all("T051" not in v for v in remaining_map.values())
    counts = collections.Counter("/".join(v) for v in remaining_map.values())
    assert dict(counts) == {"T052": 3792, "T053": 1574, "T052/T053": 344}, dict(counts)
    (HERE / "remaining-task-map.json").write_text(json.dumps(remaining_map, indent=2) + "\n")

    p1_pre = set(json.loads((HERE / "prechange-P01.json").read_text())["inherited_failures"])
    resolved_map = {}
    for k in sorted(resolved):
        pkt = "P01" if k in p1_pre else "P02"
        why = (
            "Extended composite.identification + config_delivery/direct_panel_provision/reseller_auto_provision guards now refuse composite targets before delivery, panel provisioning, or credit consumption."
            if pkt == "P01"
            else "Atomic BEGIN IMMEDIATE allowlist-bounded invoice maintenance guards in database.py now preserve composite-linked invoices (including compact secondary reseller items and TOCTOU siblings) and refuse selected cancel/delete before DELETE."
        )
        resolved_map[k] = {"tasks_before": previous_map[k], "packet": pkt, "why": why}
    (HERE / "resolved-task-map.json").write_text(json.dumps(resolved_map, indent=2) + "\n")

    resolved_by_packet = dict(collections.Counter(v["packet"] for v in resolved_map.values()))
    assert resolved_by_packet == {"P01": 31, "P02": 116}, resolved_by_packet

    summary_map = {
        "remaining": len(failures),
        "by_task_scope": dict(counts),
        "T051_remaining": 0,
        "reasons": "offline-failures.json",
        "exact_ids_and_tasks": "remaining-task-map.json",
        "resolved": "resolved-failures.json",
        "resolved_why": "resolved-task-map.json",
        "resolved_by_packet": resolved_by_packet,
        "reviewed_reason_changes": "reviewed-reason-changes.json",
        "changed_reason_count": len(changes),
        "failure_ledger_sha256": sha(HERE / "offline-failures.json"),
        "routing_note": "T052 batch 1 (P01+P02) complete; remaining T052 entry points/callers deferred to T052 batch 2+ and T053 unsupported channels to T053.",
    }
    (HERE / "remaining-task-summary.json").write_text(json.dumps(summary_map, indent=2) + "\n")

    char = [c for k, c in all_cases.items() if k.startswith("tests.characterization.")]
    factory = [c for k, c in all_cases.items() if k.startswith("tests.contract.test_provider_factory_legacy::")]
    new = [
        c for k, c in all_cases.items()
        if k.startswith((
            "tests.integration.test_composite_t052_identification_and_delivery_origin::",
            "tests.integration.test_composite_card_expiry_finding3::",
        ))
    ]
    assert len(char) == 588 and len(factory) == 53 and len(new) == 68
    assert all(c.find("failure") is None for c in char + factory + new)

    mutations = json.loads((HERE / "mutation-evidence.json").read_text())
    assert mutations["mutations"] == mutations["killed"] == 36
    assert mutations["scratch_cleaned"] and not Path(mutations["scratch"]).exists()
    assert mutations["records"][0]["cases"] == 634 and not mutations["records"][0]["failures"]
    assert len(mutations["records"]) == 37
    assert all(r["disposition"] == "killed" and r["failures"] for r in mutations["records"][1:])
    assert all(sha(ROOT / p) == h for p, h in mutations["inputs"].items())
    for record in mutations["records"]:
        logs = Path(mutations["logs"])
        assert sha(logs / (record["name"] + ".xml")) == record["junit_sha256"]
        assert sha(logs / (record["name"] + ".log")) == record["log_sha256"]

    summary = {
        "accepted": True,
        "run_id": manifest["run_id"],
        "wrapper_exit": 0,
        "source_and_tests_unchanged": True,
        "cases": len(all_cases),
        "passes": len(all_cases) - len(failures),
        "remaining_failures": len(failures),
        "resolved_failures": len(resolved),
        "resolved_by_packet": resolved_by_packet,
        "reviewed_reason_changes": len(changes),
        "new_tests": len(new),
        "new_failures": 0,
        "errors": 0,
        "skips": 0,
        "characterization_passes": 588,
        "provider_factory_passes": 53,
        "partitions": partitions,
        "ids_sha256": collection["ids_sha256"],
        "production_mutation_baseline_passes": 634,
        "valid_mutants_killed": 36,
        "survivors": 0,
        "invalid_mutations": 0,
        "remaining_by_task": dict(counts),
        "diagnostics": str(diagnostics),
        "full_inputs_sha256": sha(HERE / "full-inputs.json"),
        "mutation_evidence_sha256": sha(HERE / "mutation-evidence.json"),
        "reconciler_sha256": sha(Path(__file__)),
        "runtime_stable": True,
        "scratch_cleaned": True,
    }
    (HERE / "reconciled-offline-review.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
