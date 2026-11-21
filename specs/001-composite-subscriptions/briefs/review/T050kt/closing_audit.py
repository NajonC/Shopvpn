"""Read-only T050kt acceptance reconstruction; no pytest/campaign execution."""
from pathlib import Path
import hashlib
import importlib.util
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    sp = importlib.util.spec_from_file_location("kt_reconstructed", HERE / "variants.py")
    module = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(module)
    variants = list(module.variants(*[(ROOT / p).read_text() for p in module.SOURCES]))
    evidence = json.loads((HERE / "evidence.json").read_text())
    assert len(variants) == len(evidence["records"]) == 19
    assert not Path(evidence["scratch"]).exists()
    for (name, *texts), row in zip(variants, evidence["records"]):
        assert name == row["name"]
        assert row["source_sha256"] == {p: hashlib.sha256(s.encode()).hexdigest() for p, s in zip(module.SOURCES, texts)}
    for p, h in evidence["hashes"].items():
        assert sha(ROOT / p) == h, p
    for input_file in ("tested-inputs.json", "full-inputs.json"):
        for p, h in json.loads((HERE / input_file).read_text()).items():
            assert sha(ROOT / p) == h, p
    for row in json.loads((HERE / "run-inputs.json").read_text()):
        d = Path(row["run_dir"])
        manifest = json.loads((d / "manifest.json").read_text())
        result = json.loads((d / "result.json").read_text())
        assert manifest == row["manifest"] and result == row["result"]
        assert manifest["source"] == result["source_after"] and not result["source_changed"]
        assert manifest["timeout_seconds"] == 1800 and manifest["kill_grace_seconds"] == 15
        assert manifest["thread_id"] == "mcp:launch:c3837d8d314958ccb153b98960546d1e6045f1f88f35ffe43f7aeac43e745a24"
        assert (d / "reviewed.json").exists() and sha(d / "check.log") == row["log_sha256"]
    history = HERE.parent / "T050-closure/history/pre-GAP01-correction.json"
    for name, h in json.loads(history.read_text()).items():
        assert sha(HERE.parent / "T050-closure" / name) == h, name
    assert not Path(json.loads((HERE / "offline-output.json").read_text())["scratch"]).exists()
    review = json.loads((HERE / "offline-review.json").read_text())
    assert review["scratch_deleted"] and review["cases"] == 20249
    assert review["passes"] == 15512 and review["declared_failures"] == 4737
    print("PASS T050kt variants, tested identities, accepted run records, original artifact preservation and cleanup")

if __name__ == "__main__":
    main()
