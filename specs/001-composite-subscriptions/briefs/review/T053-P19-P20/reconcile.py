"""Independently reconcile raw collection, exact partition union and full failure messages."""
from pathlib import Path
import collections
import hashlib
import json
import re
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PRIOR = HERE.with_name("T053-P17-P18")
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
    assert len(collected) == len(layout["ids"]) == 25442
    assert hashlib.sha256("\n".join(sorted(collected)).encode()).hexdigest() == layout["ids_sha256"]
    processes = read(diagnostics / "part-processes.json")
    assert len(processes) == 8
    assert all("1048576              1048576" in p["limits"] and "shopvpn-t053-b10-" in p["cgroup"] for p in processes)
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
    assert len(old) == 190 and not set(failed) - set(old)
    resolved = {k: old[k] for k in sorted(set(old) - set(failed))}
    required = set(read(HERE / "full-config.json")["required_resolved"])
    assert required <= set(resolved) and len(resolved) == 190 and len(failed) == 0
    changes = {k: {"before": old[k], "after": v} for k, v in failed.items() if stable(old[k]) != stable(v)}
    write("full-message-deltas.json", changes)
    assert not changes, ("Independent before/after replay required", len(changes))
    previous_layout = Path(read(PRIOR / "full-inputs.json")["diagnostics"]) / "collection.json"
    prior_ids = set(read(previous_layout)["ids"])
    assert len(prior_ids) == 25393 and prior_ids <= collected
    new = collected - prior_ids
    assert len(new) == 49 and not new & set(failed)
    assert all("t053_p19_ai_admission" in k or "t053_p20_ai_parent_admission" in k for k in new)
    char = {k: c for k, c in union.items() if k.startswith("tests.characterization.")}
    factory = {k: c for k, c in union.items() if k.startswith("tests.contract.test_provider_factory_legacy::")}
    assert len(char) == 588 and len(factory) == 53 and all(c.find("failure") is None for c in [*char.values(), *factory.values()])
    unresolved_after_p19 = set(read(HERE / "prechange-P20.json")["failures"])
    assigned_p19 = set(read(HERE / "P19-inherited-targets.json"))
    assigned_p20 = set(read(HERE / "P20-inherited-targets.json"))
    absorbed_p19 = assigned_p20 - unresolved_after_p19
    assert len(absorbed_p19) == 13
    p19_observed = assigned_p19 | absorbed_p19
    assert len(p19_observed) == 49
    resolvedmap = {}
    for k in resolved:
        record = dict(plan[k], entry_packet=plan[k]["packet"], batch10_disposition="resolved",
                      resolution="Real production selected-product/owned typed-parent AI admission before sensitive reads, UI, wallet/order or provider effects; exact legacy caller contracts retained")
        record["packet"] = "T053-P19" if k in p19_observed else "T053-P20"
        resolvedmap[k] = record
    write("downstream-resolved-failures.json", {k: resolvedmap[k] for k in sorted(absorbed_p19)})
    write("boundary-refinement.json", {"reason": "P19 confirmation guards independently resolve 13 real-parent AI confirmation cases originally assigned P20; no obligation dropped", "ids": sorted(absorbed_p19)})
    remainingplan = {k: dict(plan[k], batch10_disposition="remaining") for k in sorted(failed)}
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
    assert not failed and not changes
    review = read(HERE / "offline-review.json")
    for name, digest in review["diagnostic_hashes"].items():
        assert sha(diagnostics / name) == digest, name
    assert review["exit_codes"] == [0] * 8
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
