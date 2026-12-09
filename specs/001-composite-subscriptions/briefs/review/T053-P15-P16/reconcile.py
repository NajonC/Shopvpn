"""Independently reconcile raw collection, exact partition union and full failure messages."""
from pathlib import Path
import collections
import hashlib
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PRIOR = HERE.with_name("T053-P13-P14")
read = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
write = lambda n, v: (HERE / n).write_text(json.dumps(v, indent=2) + "\n")


def stable(s):
    s = re.sub(r"0x[0-9a-fA-F]+", "<address>", s)
    s = re.sub(r"(?<=\.\.\.)[0-9a-f]{4,}(?=>)", "<address>", s)
    s = re.sub(r"/tmp/t05[23]-batch\d+-full-source-[^/]+", "<scratch>", s)
    s = re.sub(r"/tmp/t05[23]-batch\d+-ful(?=\.\.\.)", "<scratch-prefix>", s)
    s = re.sub(r"/tmp/t05[23]-(?=\.\.\.)", "<scratch-prefix>", s)
    s = re.sub(r"/tmp/pytest-of-[^/]+/pytest-\d+", "<pytest>", s)
    s = re.sub(r"pytest-state-\d+", "pytest-state-<partition>", s)
    s = re.sub(r"(?:\d{4}-\d{2}-\d{2}|\.\.\.\d{1,2})? \d{2}:\d{2}:\d{2}", "<datetime>", s)
    return re.sub(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?", "<datetime>", s)


def main():
    inputs = read(HERE / "full-inputs.json")
    assert all(sha(ROOT / p) == h for p, h in inputs["inputs"].items())
    assert inputs["runtime_stable"] and inputs["runtime_identity_begin"] == inputs["runtime_identity_end"] == read(HERE / "runtime-baseline-batch5.json")["identity_sha256"]
    assert inputs["scratch_cleaned"] and not Path(inputs["scratch"]).exists()
    diagnostics = Path(inputs["diagnostics"])
    layout = read(diagnostics / "collection.json")
    collected = set(layout["ids"])
    assert len(collected) == len(layout["ids"]) == 25343
    assert hashlib.sha256("\n".join(sorted(collected)).encode()).hexdigest() == layout["ids_sha256"]
    processes = read(diagnostics / "part-processes.json")
    assert len(processes) == 8
    assert all("1048576              1048576" in p["limits"] and "shopvpn-t053-b8-" in p["cgroup"] for p in processes)
    union, partitions = {}, []
    for part in range(8):
        tree = ET.parse(diagnostics / f"part{part}.xml")
        assert not list(tree.iter("error")) and not list(tree.iter("skipped"))
        cases = list(tree.iter("testcase"))
        rows = {c.get("classname") + "::" + c.get("name"): c for c in cases}
        assert len(rows) == len(cases) == layout["partition_counts"][part]
        expected = set()
        for selected in layout["partitions"][part]:
            path, *node = selected.split("::")
            prefix = path[:-3].replace("/", ".")
            expected.update({prefix + "::" + "::".join(node)} if node else {k for k in collected if k.startswith(prefix + "::") or k.startswith(prefix + ".")})
        assert set(rows) == expected and not set(rows) & set(union)
        union.update(rows)
        partitions.append(len(rows))
    assert set(union) == collected
    failed = {k: c.find("failure").get("message", "") for k, c in union.items() if c.find("failure") is not None}
    old = read(PRIOR / "offline-failures.json")
    plan = read(HERE / "entry-packet-plan.json")
    assert len(old) == 747 and not set(failed) - set(old)
    resolved = {k: old[k] for k in sorted(set(old) - set(failed))}
    required = set(read(HERE / "full-config.json")["required_resolved"])
    assert required <= set(resolved) and len(resolved) == 266 and len(failed) == 481
    changes = {k: {"before": old[k], "after": v} for k, v in failed.items() if stable(old[k]) != stable(v)}
    write("full-message-deltas.json", changes)
    assert not changes, ("Independent before/after replay required", len(changes))
    previous_layout = Path(read(PRIOR / "full-inputs.json")["diagnostics"]) / "collection.json"
    prior_ids = set(read(previous_layout)["ids"])
    assert len(prior_ids) == 25321 and prior_ids <= collected
    new = collected - prior_ids
    assert len(new) == 22 and not new & set(failed)
    assert all("t053_p15_service_boundaries" in k or "t053_p16_checkout_boundaries" in k for k in new)
    char = {k: c for k, c in union.items() if k.startswith("tests.characterization.")}
    factory = {k: c for k, c in union.items() if k.startswith("tests.contract.test_provider_factory_legacy::")}
    assert len(char) == 588 and len(factory) == 53 and all(c.find("failure") is None for c in [*char.values(), *factory.values()])
    resolvedmap = {k: dict(plan[k], batch8_disposition="resolved", resolution="P15 service entry or P16 renewal/add-on checkout, including downstream AI helper calls, refuses before provider/FSM/money/order/publication effects") for k in resolved}
    # Attribute each resolved ID to the first changed production boundary.
    p15_observed = set(read(HERE / "prechange-P15.json")["failures"])
    for key, record in resolvedmap.items():
        record["entry_packet"] = record["packet"]
        record["packet"] = "T053-P15" if key in p15_observed else "T053-P16"
    extra = {k: resolvedmap[k] for k in set(resolved) - required}
    assert len(extra) == 17 and all(v["entry_packet"] == "T053-P20" for v in extra.values())
    write("downstream-resolved-failures.json", extra)
    remainingplan = {k: dict(plan[k], batch8_disposition="remaining") for k in sorted(failed)}
    summary = {"cases": len(union), "passes": len(union) - len(failed), "remaining_failures": len(failed), "resolved_failures": len(resolved),
               "resolved_by_packet": dict(collections.Counter(v["packet"] for v in resolvedmap.values())), "new_tests": len(new), "new_failures": 0,
               "changed_normalized_full_message_reasons": len(changes), "remaining_by_task": {"T053": len(failed)},
               "remaining_by_packet": dict(sorted(collections.Counter(plan[k]["packet"] for k in failed).items())), "partitions": partitions,
               "ids_sha256": layout["ids_sha256"], "characterization_passes": 588, "provider_factory_passes": 53, "errors": 0, "skips": 0,
               "runtime_identity": inputs["runtime_identity_end"], "scratch_cleaned": True, "all_prior_passing_cases_preserved": True,
               "diagnostics": str(diagnostics), "full_inputs_sha256": sha(HERE / "full-inputs.json")}
    for name, value in [("offline-failures.json", failed), ("resolved-failures.json", resolved), ("remaining-task-map.json", {k: ["T053"] for k in sorted(failed)}),
                        ("remaining-packet-plan.json", remainingplan), ("resolved-task-map.json", resolvedmap), ("reconciled-offline-review.json", summary)]:
        write(name, value)
    write("saved-diagnostics.json", {"path": str(diagnostics), "files": {p.name: sha(p) for p in diagnostics.iterdir() if p.is_file()}})
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
