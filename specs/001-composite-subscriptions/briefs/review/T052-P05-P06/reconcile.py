"""Independent raw-result reconciliation for the accepted T052 batch 3 (P05+P06) tree.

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
RUN = Path("/home/nojan/.local/state/shopvpn-verification/de35b47dc5bb43d9a45493f79ba4cbc7")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def stable(s: str) -> str:
    s = re.sub(r"0x[0-9a-fA-F]+", "<address>", s.splitlines()[0])
    return re.sub(r"(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}", "<datetime>", s)


def to_junit_id(line: str) -> str:
    nodeid = line.removeprefix("FAILED ").split(" - ", 1)[0].strip()
    parts = nodeid.split("::")
    key = parts[0][:-3].replace("/", ".")
    if len(parts) > 2:
        key += "." + ".".join(parts[1:-1])
    return key + "::" + parts[-1]


def main():
    manifest = json.loads((RUN / "manifest.json").read_text())
    result = json.loads((RUN / "result.json").read_text())
    assert result["outcome"] == "passed" and result["exit_code"] == 0
    assert not result["source_changed"] and not result.get("error")
    assert manifest["thread_id"] == "mcp:launch:afc56d7a175e5069960585db9bc420528b921703912277446d5fc57a456e19bb"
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
    assert len(collected) == len(collection["ids"]) == 23748
    assert hashlib.sha256("\n".join(sorted(collected)).encode()).hexdigest() == collection["ids_sha256"]

    processes = json.loads((diagnostics / "part-processes.json").read_text())
    assert len(processes) == 8 and all("1048576              1048576" in p["limits"] for p in processes)
    assert all("shopvpn-t052-b3-acceptance-" in p["cgroup"] for p in processes)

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
    assert len(resolved) == 2104

    approved = json.loads((HERE / "reviewed-reason-changes.json").read_text())
    changes = {k for k, reason in failures.items() if stable(reason) != stable(old[k])}
    assert changes == set(approved) and len(changes) == 0

    previous_map = json.loads((HERE.with_name("T052-P03-P04") / "remaining-task-map.json").read_text())
    remaining_map = {k: previous_map[k] for k in sorted(failures)}
    assert all("T051" not in v for v in remaining_map.values())
    counts = collections.Counter("/".join(v) for v in remaining_map.values())
    assert dict(counts) == {"T052": 715, "T053": 1574, "T052/T053": 340}, dict(counts)
    (HERE / "remaining-task-map.json").write_text(json.dumps(remaining_map, indent=2) + "\n")

    p6_pre = {to_junit_id(x) for x in json.loads((HERE / "prechange-P06.json").read_text())["failed"]}
    resolved_map = {}
    for k in sorted(resolved):
        if k in p6_pre:
            pkt = "P06"
            why = (
                "Telegram extra-gateway user/Stars adapters (extra_gateway_user.py) and admin callbacks "
                "(extra_gateway_admin.py) now enforce caller-local composite refusal before order policy hooks, "
                "invoice creation, Stars pre-checkout approval, Stars metadata writes, progress acknowledgments, "
                "global admin housekeeping (including beyond page 50 and across gateways), detail rendering, "
                "or cancellation."
            )
        else:
            pkt = "P05"
            why = (
                "Extra-gateway payment engine (extra_gateway_payment.py: create_invoice_for, ref_still_payable, "
                "check_invoice, process_invoice, deliver, _finalize_reseller, process_stars_payment, poll_loop) "
                "now refuses composite orders (including Finding 1/2 bank reverse links and custom origin) and "
                "composite fixed-product multi-item reseller requests before pending lookup, gateway I/O, "
                "status shortcuts, Stars metadata writes, fulfillment, or poll last_checked insertion."
            )
        resolved_map[k] = {"tasks_before": previous_map[k], "packet": pkt, "why": why}
    (HERE / "resolved-task-map.json").write_text(json.dumps(resolved_map, indent=2) + "\n")

    resolved_by_packet = dict(collections.Counter(v["packet"] for v in resolved_map.values()))
    assert resolved_by_packet == {"P05": 1092, "P06": 1012}, resolved_by_packet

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
        "routing_note": "T052 batch 3 (P05+P06) complete; all extra_gateway_* T052 failures resolved; remaining T052 callers deferred to T052 batch 4+ and T053 unsupported channels to T053.",
    }
    (HERE / "remaining-task-summary.json").write_text(json.dumps(summary_map, indent=2) + "\n")

    char = [c for k, c in all_cases.items() if k.startswith("tests.characterization.")]
    factory = [c for k, c in all_cases.items() if k.startswith("tests.contract.test_provider_factory_legacy::")]
    new = [
        c for k, c in all_cases.items()
        if k.startswith((
            "tests.integration.test_composite_t052_p05_extra_gateway_payment::",
            "tests.integration.test_composite_t052_p06_extra_gateway_adapters::",
        ))
    ]
    assert len(char) == 588 and len(factory) == 53 and len(new) == 141, (len(char), len(factory), len(new))
    assert all(c.find("failure") is None for c in char + factory + new)

    mutations = json.loads((HERE / "mutation-evidence.json").read_text())
    assert mutations["mutations"] == mutations["killed"] == 51
    assert mutations["scratch_cleaned"] and not Path(mutations["scratch"]).exists()
    assert mutations["records"][0]["cases"] == 637 and not mutations["records"][0]["failures"]
    assert len(mutations["records"]) == 52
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
        "production_mutation_baseline_passes": 637,
        "valid_mutants_killed": 51,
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
