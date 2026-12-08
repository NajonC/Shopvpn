"""Independently reconcile final raw partition and real-production mutation data."""
from pathlib import Path
import collections
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RUN = Path("/home/nojan/.local/state/shopvpn-verification/caa3ef5cc5054dc1b514f7e58cd4bc65")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def stable(reason):
    reason = re.sub(r"0x[0-9a-fA-F]+", "<address>", reason)
    reason = re.sub(r"(?<=\.\.\.)[0-9a-f]{4,}(?=>)", "<address>", reason)
    reason = re.sub(r"/tmp/t052-batch[345]-full-source-[^/]+", "<scratch>", reason)
    reason = re.sub(r"/tmp/t052-batch[345]-ful(?=\.\.\.)", "<scratch-prefix>", reason)
    reason = re.sub(r"/tmp/pytest-of-[^/]+/pytest-\d+", "<pytest>", reason)
    reason = re.sub(r"pytest-state-\d+", "pytest-state-<partition>", reason)
    reason = re.sub(r"(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}", "<datetime>", reason)
    return re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?", "<datetime>", reason)


def cases(path):
    tree = ET.parse(path)
    assert not list(tree.iter("error")) and not list(tree.iter("skipped")), path
    items = list(tree.iter("testcase"))
    result = {c.get("classname") + "::" + c.get("name"): c for c in items}
    assert len(result) == len(items), path
    return result


def failures(items):
    return {k: c.find("failure").get("message", "") for k, c in items.items() if c.find("failure") is not None}


def main():
    manifest = json.loads((RUN / "manifest.json").read_text())
    result = json.loads((RUN / "result.json").read_text())
    assert result["outcome"] == "passed" and result["exit_code"] == 0 and not result["source_changed"] and not result["error"]
    assert manifest["thread_id"] == "mcp:launch:2305455bd91f77bc1428feb4f139d14be67cc826c1dd6f69c2b2fa1cdb48a6e7"
    assert manifest["timeout_seconds"] == 1800 and manifest["kill_grace_seconds"] == 15
    assert all(sha(Path(p)) == v for p, v in manifest["source"]["files_sha256"].items())
    inputs = json.loads((HERE / "full-inputs.json").read_text())
    assert all(sha(ROOT / p) == v for p, v in inputs["inputs"].items())
    assert inputs["runtime_stable"] and inputs["runtime_identity_begin"] == inputs["runtime_identity_end"]
    assert inputs["scratch_cleaned"] and not Path(inputs["scratch"]).exists()
    diagnostics = Path(inputs["diagnostics"])
    observed = json.loads((HERE / "offline-review.json").read_text())
    assert all(sha(diagnostics / p) == v for p, v in observed["diagnostic_hashes"].items())
    collection = json.loads((diagnostics / "collection.json").read_text())
    collected = set(collection["ids"])
    assert len(collected) == len(collection["ids"]) == 24036
    assert hashlib.sha256("\n".join(sorted(collected)).encode()).hexdigest() == collection["ids_sha256"]
    processes = json.loads((diagnostics / "part-processes.json").read_text())
    assert len(processes) == 8 and all("1048576              1048576" in p["limits"] for p in processes)
    assert all("shopvpn-t052-b5-" in p["cgroup"] for p in processes)
    union, partitions = {}, []
    for i in range(8):
        part = cases(diagnostics / f"part{i}.xml")
        assert len(part) == collection["partition_counts"][i]
        expected = set()
        for selected in collection["partitions"][i]:
            path, *node = selected.split("::")
            prefix = path[:-3].replace("/", ".")
            expected.update({prefix + "::" + "::".join(node)} if node else {k for k in collected if k.startswith(prefix + "::") or k.startswith(prefix + ".")})
        assert set(part) == expected and not (set(part) & set(union))
        union.update(part)
        partitions.append(len(part))
    assert set(union) == collected
    failed = failures(union)
    assert failed == json.loads((HERE / "offline-failures.json").read_text())
    config = json.loads((HERE / "full-config.json").read_text())
    old = json.loads((ROOT / config["baseline"]).read_text())
    assert not (set(failed) - set(old))
    resolved = set(old) - set(failed)
    assert len(resolved) == 372 and set(config["required_resolved"]) <= resolved
    previous = HERE.with_name("T052-P07-P08")
    prior_collection = json.loads((Path(json.loads((previous / "full-inputs.json").read_text())["diagnostics"]) / "collection.json").read_text())
    assert len(prior_collection["ids"]) == 23928 and set(prior_collection["ids"]) <= collected
    new = collected - set(prior_collection["ids"])
    assert len(new) == 108 and not (new & set(failed))
    reviewed = json.loads((HERE / "reviewed-reason-changes.json").read_text())
    changes = {k: {"before": old[k], "after": v} for k, v in failed.items() if stable(old[k]) != stable(v)}
    assert len(changes) == 44 and set(changes) == set(reviewed)
    for k, delta in changes.items():
        assert reviewed[k]["before"] == delta["before"] and reviewed[k]["after"] == delta["after"]
    reason_review = json.loads((HERE / "reason-review.json").read_text())
    assert reason_review["semantic_changes_verified"] == 44 and reason_review["source_unchanged"] and reason_review["scratch_cleaned"]
    reason_logs = Path(reason_review["diagnostics"])
    assert all(sha(reason_logs / p) == v for p, v in reason_review["diagnostic_hashes"].items())
    (HERE / "full-message-deltas.json").write_text(json.dumps(changes, indent=2) + "\n")
    task_map = json.loads((previous / "remaining-task-map.json").read_text())
    remaining = {k: task_map[k] for k in sorted(failed)}
    counts = dict(collections.Counter("/".join(v) for v in remaining.values()))
    assert counts == {"T052": 15, "T053": 1535, "T052/T053": 102}, counts
    (HERE / "remaining-task-map.json").write_text(json.dumps(remaining, indent=2) + "\n")
    p9_pre = set(json.loads((HERE / "prechange-P09.json").read_text())["failures"])
    resolved_map = {}
    for k in sorted(resolved):
        p9 = k in p9_pre or "test_payment_later[later-receipt]" in k or "test_request_receipt[composite_request-" in k
        packet = "T052-P09" if p9 else "T052-P10"
        why = ("Telegram purchase/name/coupon, typed payment entry/status and receipt/gift guards, including owned-origin refusal and durable unconsumed composite gift claim"
               if p9 else "Telegram reseller/request/payment/menu/cancel/trial and supported list exclusion or shared custom-gateway invoice guard; unsupported entry functions remain unchanged")
        resolved_map[k] = {"historical_tasks": task_map[k], "packet": packet, "before": old[k], "resolution": why}
    (HERE / "resolved-task-map.json").write_text(json.dumps(resolved_map, indent=2) + "\n")
    by_packet = dict(collections.Counter(v["packet"] for v in resolved_map.values()))
    assert by_packet == {"T052-P09": 198, "T052-P10": 174}, by_packet
    mutations = json.loads((HERE / "mutation-evidence.json").read_text())
    assert mutations["mutations"] == mutations["killed"] == 124 and "prior_prefix" not in mutations
    assert mutations["scratch_cleaned"] and not Path(mutations["scratch"]).exists()
    assert all(sha(ROOT / p) == v for p, v in mutations["inputs"].items())
    logs = Path(mutations["logs"])
    records = mutations["records"]
    assert len(records) == 125 and records[0]["cases"] == 801 and not records[0]["failures"] and records[0]["exit_code"] == 0
    sys.path.insert(0, str(HERE))
    from mutations import SOURCES, variants
    baseline = {p: (ROOT / p).read_text() for p in SOURCES}
    variants_by_name = {n: (p, s, t) for n, p, s, t in variants(baseline)}
    assert len(variants_by_name) == 124
    for record in records:
        xml = logs / (record["name"] + ".xml")
        assert sha(xml) == record["junit_sha256"] and sha(logs / (record["name"] + ".log")) == record["log_sha256"]
        items = cases(xml)
        assert len(items) == record["cases"] and failures(items) == record["failures"]
        if record["name"] != "unmodified-production":
            path, source, targets = variants_by_name[record["name"]]
            assert source != baseline[path] and record["path"] == path
            assert hashlib.sha256(source.encode()).hexdigest() == record["source_sha256"]
            assert record["disposition"] == "killed" and record["exit_code"] == 1 and record["failures"]
            assert record["command"][4:record["command"].index("--network=deny")] == targets
    pre = mutations["prechange"]
    assert pre["cases"] == 108 and len(pre["failures"]) == 84
    assert failures(cases(logs / (pre["name"] + ".xml"))) == pre["failures"]
    chars = {k: c for k, c in union.items() if k.startswith("tests.characterization.")}
    factory = {k: c for k, c in union.items() if k.startswith("tests.contract.test_provider_factory_legacy::")}
    assert len(chars) == 588 and len(factory) == 53 and not failures(chars) and not failures(factory)
    summary = {"run_id": manifest["run_id"], "source_and_tests_unchanged": True,
               "cases": len(union), "passes": len(union) - len(failed), "remaining_failures": len(failed),
               "resolved_failures": len(resolved), "resolved_by_packet": by_packet,
               "effective_remaining_T052_obligations": 53, "effective_remaining_by_task": {"T052/T053": 53, "T053": 1599},
               "resolved_by_task": dict(collections.Counter("/".join(task_map[k]) for k in resolved)),
               "remaining_by_task": counts, "new_tests": len(new), "new_failures": 0,
               "reviewed_downstream_diagnostic_changes": 44, "paired_upstream_state_changes": 0,
               "partitions": partitions, "ids_sha256": collection["ids_sha256"],
               "characterization_passes": 588, "provider_factory_passes": 53, "errors": 0, "skips": 0,
               "production_mutation_baseline_passes": 801, "valid_mutants_killed": 124,
               "survivors": 0, "invalid_mutations": 0, "fresh_campaign_no_reused_prefix": True,
               "prepacket_cases": 108, "prepacket_expected_failures": 84, "prepacket_controls": 24,
               "runtime_stable": True, "scratch_cleaned": True, "diagnostics": str(diagnostics),
               "full_inputs_sha256": sha(HERE / "full-inputs.json"),
               "mutation_evidence_sha256": sha(HERE / "mutation-evidence.json")}
    (HERE / "reconciled-offline-review.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
