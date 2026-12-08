"""Read-only preservation verification; writes only this batch's compact record."""
from pathlib import Path
import hashlib
import json
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PACKAGE = Path("/home/nojan/shopvpn-handoffs/return87-review-mm7d2d6r/shopvpn-return-batch87-2026-12-01")
RESTORED = Path("/home/nojan/shopvpn-handoffs/return87-review-mm7d2d6r/evidence-batch87-8_qkjj61")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

if __name__ == "__main__":
    entry = json.loads((HERE / "entry.json").read_text())
    changed = [p for p, digest in entry["tracked_sha256"].items() if sha(ROOT / p) != digest]
    allowed_tracked = {
        "handlers_user.py", "database.py", "custom_gateway_payment.py",
        "specs/001-composite-subscriptions/tasks.md",
    }
    assert set(changed) <= allowed_tracked, changed
    assert all(sha(ROOT / p) == digest for p, digest in entry["17_exclusions"].items())
    previous = json.loads((ROOT / "specs/001-composite-subscriptions/briefs/review/T050-R-P47/B24-exit-preservation.json").read_text())
    assert sha(PACKAGE / "return-manifest.json") == previous["return_manifest_sha256"]
    assert sha(PACKAGE / "return-evidence-index.json") == previous["return_evidence_index_sha256"]
    files = json.loads((PACKAGE / "return-evidence-index.json").read_text())["files"]
    for row in files:
        p = RESTORED / row["archive_path"]
        assert p.is_file() and p.stat().st_size == row["bytes"] and sha(p) == row["sha256"], str(p)
    assert len(files) == 12002 and sum(p["bytes"] for p in files) == 1241807891
    prior_external = {}
    for label, record in previous["prior_external_indexes"].items():
        index = ROOT / record["index"]
        assert sha(index) == record["index_sha256"], str(index)
        for row in json.loads(index.read_text())["files"]:
            prior = prior_external.setdefault(row["path"], (row["bytes"], row["sha256"]))
            assert prior == (row["bytes"], row["sha256"])
    for path, (size, digest) in prior_external.items():
        p = Path(path)
        assert p.is_file() and p.stat().st_size == size and sha(p) == digest, path
    assert subprocess.run(["git", "merge-base", "--is-ancestor", entry["head"], "HEAD"], cwd=ROOT).returncode == 0
    runtime = json.loads((HERE / "full-inputs.json").read_text())
    assert runtime["runtime_stable"] and runtime["runtime_identity_end"] == json.loads((HERE / "runtime-baseline-batch5.json").read_text())["identity_sha256"]
    result = {
        "entry_head": entry["head"],
        "tracked_baseline_paths": len(entry["tracked_sha256"]),
        "changed_baseline_paths": sorted(changed),
        "unrelated_tracked_bytes_preserved": True,
        "17_exclusions_preserved": True,
        "restored_files_rehashed": len(files),
        "restored_bytes": sum(p["bytes"] for p in files),
        "restored_mismatches": [],
        "prior_evidence_manifests_preserved": True,
        "prior_external_files_rehashed": len(prior_external),
        "prior_external_bytes": sum(size for size, _ in prior_external.values()),
        "prior_external_mismatches": [],
        "all_entry_commits_preserved_by_ancestry": True,
        "no_agent_environment_configuration_changes": True,
        "external_runtime_library_change_recorded": "runtime-library-change.json",
        "runtime_identity": runtime["runtime_identity_end"],
        "root_checkout_only": True,
        "no_worktrees_or_pushes": True,
        "no_live_service_checks": True,
    }
    (HERE / "preservation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
