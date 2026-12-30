"""Replay the seeded benchmark with unrestricted XY translations under an L1 budget."""
from collections import Counter
from multiprocessing import Pool
from time import perf_counter
import argparse
import json
import random

from joint_bench import fixture, scene
from gate.joint import solve_joint
from gate.native import Worker, compare
from multiprocessing.util import Finalize


worker = None


def batch(args):
    global worker
    data, binary = args
    if worker is None:
        worker = Worker(binary)
        Finalize(None, worker.close, exitpriority=10)
    ir, bounds = fixture()
    counts = Counter()
    times = []
    scenes = []
    for index, boxes, choices in data:
        budget = sum(domain[-1][0] for domain in choices)
        start = perf_counter()
        result = solve_joint(ir, ["m", "m", "m", "block"], boxes,
                             ["lock", "move", "move", "lock"], limit=budget)
        times.append(perf_counter()-start)
        counts[result["status"]] += 1
        counts[result.get("engine","other")] += 1
        if result["status"] != ("unsat" if index % 2 else "repaired"):
            raise RuntimeError((index, result))
        if "after" in result:
            if result["cost_dbu"] != budget:
                raise RuntimeError("unexpected optimum")
            scenes.append(result["after"])
    if scenes:
        counts["native_predicates"] = compare(worker, bounds, scenes)
    return counts, times


def batches(args):
    rng = random.Random(args.seed)
    for start in range(0, args.count, 100):
        yield [(i, *scene(rng, i)[:2]) for i in range(start, min(start+100, args.count))], args.native


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", required=True)
    parser.add_argument("--count", type=int, default=100000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.count <= 0:
        parser.error("positive count required")
    start = perf_counter()
    totals, latency = Counter(), []
    with Pool(args.workers) as pool:
        for counts, durations in pool.imap_unordered(batch, batches(args)):
            totals.update(counts)
            latency.extend(durations)
        pool.close()
        pool.join()
    wall = perf_counter()-start
    latency.sort()
    print(json.dumps(dict(count=args.count, workers=args.workers, seed=args.seed,
                          counts=totals, wall_seconds=wall, scenes_per_second=args.count/wall,
                          solve_ms={p: latency[(p*args.count-1)//100]*1000 for p in (50,95,99,100)}),
                     indent=2))
