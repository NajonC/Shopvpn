"""Read-only final branch, tested bytes, preservation and settlement check."""
from pathlib import Path
import hashlib
import json
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
read = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


if __name__ == "__main__":
    entry = read(HERE / "entry.json")
    assert subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip() == "001-composite-subscriptions-impl"
    assert subprocess.run(["git", "merge-base", "--is-ancestor", entry["head"], "HEAD"], cwd=ROOT).returncode == 0
    assert not subprocess.check_output(["git", "diff", "--name-only"], cwd=ROOT)
    assert not subprocess.check_output(["git", "diff", "--cached", "--name-only"], cwd=ROOT)
    untracked = {p for p in subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=ROOT).decode().split("\0") if p}
    assert len(untracked) == 17 and untracked == set(entry["17_exclusions"])
    assert all(sha(ROOT / p) == h for p, h in entry["17_exclusions"].items())
    changed = {p for p, h in entry["tracked_sha256"].items() if sha(ROOT / p) != h}
    assert changed == {"miniapp/server.py", "specs/001-composite-subscriptions/tasks.md"}
    inputs = read(HERE / "full-inputs.json")
    assert all(sha(ROOT / p) == h for p, h in inputs["inputs"].items())
    assert inputs["runtime_stable"] and inputs["runtime_identity_end"] == read(HERE / "runtime-baseline-batch5.json")["identity_sha256"]
    mutation = read(HERE / "mutation-evidence.json")
    assert all(sha(ROOT / p) == h for p, h in mutation["inputs"].items())
    assert mutation["scratch_cleaned"] and inputs["scratch_cleaned"]
    assert not Path(mutation["scratch"]).exists() and not Path(inputs["scratch"]).exists()
    for row in read(HERE / "runner-settlement.json").values():
        run = Path(row["run_dir"])
        assert row["acknowledged"] and (run / "reviewed.json").is_file()
        result = read(run / "result.json")
        assert result["outcome"] == "passed" and result["exit_code"] == 0
        assert not result["source_changed"] and not result["error"]
    assert len(read(HERE / "runner-settlement.json")) == 3
    for row in read(HERE / "delegation-settlement.json").values():
        assert row["status"] == "completed" and not row["has_pending_child_runs"]
        assert row["requested_provider"] == "antigravity" and row["requested_model"] == row["returned_model"] == "gemini-4-hydrogen"
        assert row["executed_model"] == "gemini-4-hydrogen-xhigh" and row["options"] == {"thought_level": "xhigh"}
    for pid in [367552, 367629, 414094]:
        cmdline = Path(f"/proc/{pid}/cmdline")
        assert not cmdline.exists() or b"verification_runner.py" not in cmdline.read_bytes(), pid
    tasks = (ROOT / "specs/001-composite-subscriptions/tasks.md").read_text()
    assert all(f"- [X] {t} " in tasks for t in ["T050", "T051", "T052"])
    assert "- [ ] T053 " in tasks
    for name in ["T053-P03.md", "T053-P04.md"]:
        assert "**Status**: accepted" in (HERE.parents[1] / name).read_text()
    print(json.dumps({"head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                      "branch": "001-composite-subscriptions-impl", "tracked_clean": True,
                      "exact_17_preserved_untracked": True, "tested_source_unchanged": True,
                      "baseline_tracked_paths_protected": len(entry["tracked_sha256"]),
                      "all_coders_and_verification_runners_settled": True,
                      "T050": "[X]", "T051": "[X]", "T052": "[X]", "T053": "[ ]"}))
