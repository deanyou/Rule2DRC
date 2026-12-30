"""Summarize five complete, paired GDS JSONL runs (optionally gzip)."""
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gate.longtail import compare_runs


def read(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs=5)
    args = parser.parse_args()
    if len({Path(p).resolve() for p in args.runs}) != 5:
        parser.error("provide five distinct run files")
    runs = [read(path) for path in args.runs]
    # Reject exact copies even if renamed, recompressed or reordered.
    digests = [hashlib.sha256(json.dumps(sorted(run, key=lambda r: (r["path"], r["id"])),
                                         sort_keys=True).encode()).hexdigest() for run in runs]
    if len(set(digests)) != 5:
        parser.error("duplicate run contents")
    report = compare_runs(runs)
    report["run_sha256"] = digests
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
