"""Python-only benchmark. No native/KLayout or signoff coverage is claimed."""
import argparse
from collections import Counter
import json
import random
from time import perf_counter

from joint_bench import fixture, scene
from gate.joint import audit, solve_joint


def run(count=100000, seed=42):
    ir, bounds = fixture()
    rng = random.Random(seed)
    counts = Counter()
    start = perf_counter()
    for i in range(count):
        boxes, choices, bad = scene(rng, i)
        budget = sum(domain[-1][0] for domain in choices)
        result = solve_joint(ir, ["m", "m", "m", "block"], boxes,
                             ["lock", "move", "move", "lock"], limit=budget)
        expected = "unsat" if i % 2 else "repaired"
        if result["status"] != expected:
            raise RuntimeError((i, result))
        if expected == "repaired":
            if result["cost_dbu"] != budget or not audit(bounds, boxes, result["after"], 1)["accepted"]:
                raise RuntimeError((i, "repair mismatch"))
        negative = audit(bounds, boxes, bad, 1)
        if negative["accepted"] or negative["introduced"] != [(1, 1, 2)]:
            raise RuntimeError((i, "negative not blocked"))
        counts[result["status"]] += 1
        counts[result.get("engine", "other")] += 1
        counts["negative_blocked"] += 1
    return {"count": count, "seed": seed, "counts": dict(counts),
            "wall_seconds": perf_counter()-start, "coverage": "python_only"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.count <= 0:
        parser.error("positive count required")
    print(json.dumps(run(args.count, args.seed), indent=2))
