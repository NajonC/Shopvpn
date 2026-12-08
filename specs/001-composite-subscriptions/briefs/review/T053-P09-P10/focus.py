"""Run explicit caller-boundary selectors without altering any test expectation."""
from pathlib import Path
import argparse
import json
import os
import resource
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


class Selection:
    def __init__(self, rules):
        self.rules = rules

    def pytest_collection_modifyitems(self, config, items):
        keep, remove = [], []
        matched = [0] * len(self.rules)
        for item in items:
            selected = False
            for i, rule in enumerate(self.rules):
                if (item.nodeid.startswith(rule["target"])
                    and rule.get("contains", "") in item.nodeid
                    and not any(x in item.nodeid for x in rule.get("exclude", []))):
                    selected = True
                    matched[i] += 1
            (keep if selected else remove).append(item)
        assert all(matched), list(zip(self.rules, matched))
        items[:] = keep
        config.hook.pytest_deselected(items=remove)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("packet", choices=["P09", "P10", "P10-supplement"])
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    resource.setrlimit(resource.RLIMIT_NOFILE, (1048576, 1048576))
    import pytest
    rules = json.loads((HERE / f"{args.packet}-targets.json").read_text())
    paths = sorted({r["target"].split("::")[0] for r in rules})
    code = pytest.main([*paths, "--network=deny", "-q", "--tb=short",
                       "-p", "no:cacheprovider", "-p", "no:warnings",
                       f"--junitxml={out}/tests.xml"], plugins=[Selection(rules)])
    tree = ET.parse(out / "tests.xml")
    cases = list(tree.iter("testcase"))
    failures = {c.get("classname") + "::" + c.get("name"): c.find("failure").get("message", "")
                for c in cases if c.find("failure") is not None}
    result = {"packet": args.packet, "revision": subprocess.check_output(
                  ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "cases": len(cases), "passes": len(cases) - len(failures),
              "failures": failures, "errors": len(list(tree.iter("error"))),
              "skips": len(list(tree.iter("skipped"))), "exit_code": code}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "failures"}), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
