"""Final source/evidence/task-state preservation audit, without running services."""
from pathlib import Path
import hashlib
import json
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
read = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    full = read(HERE / "full-inputs.json")
    assert all(sha(ROOT / p) == h for p, h in full["inputs"].items())
    for name in ["mutation-evidence.json", "mutation-race-evidence.json"]:
        record = read(HERE / name)
        assert all(sha(ROOT / p) == h for p, h in record["inputs"].items())
        assert record["scratch_cleaned"] and not Path(record["scratch"]).exists()
    entry = read(HERE / "entry.json")
    changed = [p for p, h in entry["tracked_sha256"].items() if sha(ROOT / p) != h]
    assert set(changed) == {"miniapp/server.py", "admin_panel/server.py", "specs/001-composite-subscriptions/tasks.md"}
    assert len(entry["17_exclusions"]) == 17 and all(sha(ROOT / p) == h for p, h in entry["17_exclusions"].items())
    assert subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip() == "001-composite-subscriptions-impl"
    subprocess.run(["git", "merge-base", "--is-ancestor", entry["head"], "HEAD"], cwd=ROOT, check=True)
    tasks = (ROOT / "specs/001-composite-subscriptions/tasks.md").read_text()
    assert all(f"- [X] {task} " in tasks for task in ["T050", "T051", "T052"]) and "- [ ] T053 " in tasks
    runners = read(HERE / "runner-settlement.json")
    assert len(runners) == 6
    for rid, row in runners.items():
        directory = Path(row["run_dir"])
        result, manifest = read(directory / "result.json"), read(directory / "manifest.json")
        assert (directory / "reviewed.json").exists() and row["state"] == "reviewed_acknowledged"
        assert not result["source_changed"] and manifest["thread_id"] == entry["worker_thread"]
        assert manifest["timeout_seconds"] == 1800 and manifest["kill_grace_seconds"] == 15
    assert all(row["status"] == "completed" and not row["has_pending_child_runs"] and not row["has_pending_question"] for row in read(HERE / "delegation-settlement.json").values())
    summary = {"tested_production_test_and_support_hashes_unchanged": True, "baseline_tracked_paths": len(entry["tracked_sha256"]),
               "changed_baseline_paths": sorted(changed), "preserved_untracked_exclusions": 17, "all_six_runners_reviewed_acknowledged": True,
               "both_coder_children_completed_without_pending_work": True, "T050_T051_T052_checked_T053_unchecked": True,
               "unpublished_history_preserved": True, "owned_scratch_cleaned": True, "no_config_skill_or_live_service_changes": True}
    (HERE / "final-audit.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
