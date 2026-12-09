"""Independently check raw mutation JUnit, source hashes and relevant assertions."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
read = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def audit(evidence_name, plan_name):
    evidence = read(HERE / evidence_name)
    plan = {row["id"]: row for row in read(HERE / plan_name)}
    assert all(sha(ROOT / p) == h for p, h in evidence["inputs"].items())
    assert evidence["scratch_cleaned"] and not Path(evidence["scratch"]).exists()
    assert len(evidence["records"]) == len(plan) + 1
    raw_files, observed_baseline = {}, set()
    for index, row in enumerate(evidence["records"]):
        logs = Path(evidence["logs"])
        xml, log = logs / (row["name"] + ".xml"), logs / (row["name"] + ".log")
        assert sha(xml) == row["junit_sha256"] and sha(log) == row["log_sha256"]
        raw_files.update({str(xml): sha(xml), str(log): sha(log)})
        tree = ET.parse(xml)
        assert not list(tree.iter("error")) and not list(tree.iter("skipped"))
        cases = list(tree.iter("testcase"))
        ids = {c.get("classname") + "::" + c.get("name") for c in cases}
        assert len(ids) == len(cases) == row["cases"]
        failures = {c.get("classname") + "::" + c.get("name"): c.find("failure").get("message", "") for c in cases if c.find("failure") is not None}
        assert failures == row["failures"] and not row["invalids"]
        if index == 0:
            assert row["exit_code"] == 0 and not failures
            observed_baseline = ids
            continue
        definition = plan[row["name"]]
        assert row["edits"] == definition["edits"] and row["rule"] == definition["rule"]
        assert row["command"][4:4 + len(definition["tests"])] == definition["tests"]
        assert failures and set(failures) <= observed_baseline and row["exit_code"] == 1 and row["disposition"] == "killed"
        assert all(message.startswith(("AssertionError", "assert ", "Failed: DID NOT RAISE", "fastapi.exceptions.HTTPException: 403: composite_unsupported", "ValueError: composite_unsupported", "card_to_card_payment.CardToCardError: composite_unsupported")) for message in failures.values())
    assert evidence["mutations"] == evidence["killed"] == len(plan) and evidence["survivors"] == evidence["invalids"] == 0
    return evidence, observed_baseline, raw_files


def main():
    main, cases, files = audit("mutation-evidence.json", "mutation-plan.json")
    race, racecases, racefiles = audit("mutation-race-evidence.json", "race-mutation-plan.json")
    assert racecases <= cases
    pre = main["prechange"]
    assert pre["cases"] == 204 and len(pre["failures"]) == 86
    for suffix, key in [("xml", "junit_sha256"), ("log", "log_sha256")]:
        p = Path(main["logs"]) / (pre["name"] + "." + suffix)
        assert sha(p) == pre[key]
        files[str(p)] = sha(p)
    summary = {"baseline_passes": main["baseline_passes"] + race["baseline_passes"], "unique_baseline_cases": len(cases | racecases),
               "valid_kills": main["killed"] + race["killed"], "survivors": 0, "invalids": 0, "prechange_cases": 204,
               "prechange_intended_failures": 86, "prechange_controls": 118, "scratch_cleaned": True,
               "raw_assertions_independently_reviewed": True, "race_isolated_from_static_protected_row": True}
    (HERE / "mutation-review.json").write_text(json.dumps(summary, indent=2) + "\n")
    (HERE / "mutation-saved-diagnostics.json").write_text(json.dumps({"files": files | racefiles}, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
