"""Rehash later historical raw evidence, including superseded batch5 diagnostics."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
PRIOR = HERE.with_name("T053-P15-P16")
read = lambda p: json.loads(p.read_text())
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    expected = dict(read(PRIOR / "all-prior-external-preservation.json")["files"])
    for path in PRIOR.rglob("mutation-evidence.json"):
        record = read(path)
        logs = Path(record["logs"])
        for row in record["records"] + ([record["prechange"]] if "prechange" in record else []):
            for suffix, key in [("xml", "junit_sha256"), ("log", "log_sha256")]:
                if key in row:
                    expected[str(logs / (row["name"] + "." + suffix))] = row[key]
    for saved in PRIOR.rglob("saved-diagnostics.json"):
        record = read(saved)
        root = record.get("path", record.get("diagnostics"))
        directory = Path(root) if root is not None else None
        for name, digest in record["files"].items():
            path = Path(name)
            if not path.is_absolute():
                assert directory is not None, (saved, name)
                path = directory / path
            previous = expected.setdefault(str(path), digest)
            assert previous == digest, str(path)
    for path in PRIOR.rglob("full-inputs.json"):
        record = read(path)
        review = path.with_name("offline-review.json")
        if review.exists():
            expected.update({str(Path(record["diagnostics"]) / name): digest for name, digest in read(review).get("diagnostic_hashes", {}).items()})
    for path, digest in expected.items():
        assert Path(path).is_file() and sha(Path(path)) == digest, path
    result = {"files": expected, "count": len(expected), "bytes": sum(Path(p).stat().st_size for p in expected), "mismatches": []}
    (HERE / "all-prior-external-preservation.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "files"}))


if __name__ == "__main__":
    main()
