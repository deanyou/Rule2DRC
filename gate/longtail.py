"""Repeated-run latency summaries; missing or invalid evidence fails closed."""
from collections import Counter
from math import ceil, isfinite
from pathlib import PurePosixPath


def _duration(value):
    value = float(value)
    if not isfinite(value) or value < 0:
        raise ValueError("invalid duration")
    return value


def summarize(rows, threshold=50):
    rows = list(rows)
    if not rows:
        raise ValueError("empty latency sample")
    threshold = _duration(threshold)
    if threshold == 0:
        raise ValueError("threshold must be positive")
    times = sorted(_duration(r["ms"]) for r in rows)
    n = len(times)
    def pct(q):
        return times[ceil(n*q)-1]
    slow = [r for r in rows if _duration(r["ms"]) >= threshold]
    stages = Counter()
    for r in rows:
        values = {k: _duration(v) for k, v in r.get("stage_ms", {}).items()}
        if _duration(r["ms"]) >= threshold:
            stages[max(values, key=lambda k: (values[k], k)) if values else "unattributed"] += 1
    statuses = Counter(r.get("status", "unknown") for r in rows)
    return {"count": n, "p50": pct(.50), "p95": pct(.95),
            "p99": pct(.99), "max": times[-1], "slow": len(slow),
            "slow_stages": dict(stages), "statuses": dict(statuses)}


def compare_runs(runs, threshold=50, *, expected_runs=5, expected_count=10000):
    """Only paired, complete runs may satisfy the latency gate.

    Different repair decisions or recipes are not comparable. Timing alone
    never establishes correctness; accepted status comes from the verifier.
    """
    runs = [list(r) for r in runs]
    if expected_runs <= 0 or expected_count <= 0:
        raise ValueError("invalid expected coverage")
    if len(runs) != expected_runs or any(len(r) != expected_count for r in runs):
        raise ValueError("incomplete benchmark")
    baseline = None
    for run in runs:
        records = {}
        families = {}
        for row in run:
            key = row["path"], row["id"]
            family = PurePosixPath(row["path"]).parent.name
            split = row["split"]
            if split not in ("train", "test") or families.setdefault(family, split) != split:
                raise ValueError("invalid family split")
            if key in records:
                raise ValueError("duplicate sample")
            records[key] = tuple(row[k] for k in
                                 ("split", "kind", "dx", "dy", "trim", "status")) + (row.get("moves"),)
        if baseline is None:
            baseline = records
        elif records != baseline:
            raise ValueError("benchmark recipes or repair outcomes differ")
    reports = [summarize(r, threshold) for r in runs]
    return {"runs": reports, "stable_max": max(r["max"] for r in reports),
            "stable_p99": max(r["p99"] for r in reports),
            "stable_slow": max(r["slow"] for r in reports),
            "verified": all(r["statuses"] == {"accepted": expected_count} for r in reports),
            "passed": all(r["slow"] == 0 and r["statuses"] == {"accepted": expected_count}
                          for r in reports)}
