"""Seeded bounded-domain joint repair benchmark with adversarial single edits."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import sys
from time import perf_counter as now

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gate.joint import audit, bindings, finite_moves
from gate.native import Worker, compare
from contextlib import nullcontext
from rule_ir import compile_ir


def fixture():
    ir = compile_ir({"layers": {"m": [1, 0], "block": [2, 0]}, "rules": [
        {"type": "width_min", "layer": "m", "threshold": 0.01},
        {"type": "spacing_self", "layer": "m", "threshold": 0.01},
        {"type": "no_overlap", "layer": "m", "other_layer": "block"}]})
    return ir, bindings(ir, ["m", "m", "m", "block"], {})


def scene(rng, index):
    w, h = rng.randint(10, 120), rng.randint(10, 120)
    delta = rng.randint(1, 9)
    slack = rng.randrange(delta)
    b = w+10-delta
    c = b+w+10+slack
    shift = delta-slack
    room = rng.randrange(shift) if index % 2 else shift+rng.randrange(10)
    stop = c+w+room
    boxes = [[x, 0, x+w, h] for x in (0, b, c, stop)]
    zero = [(0, 0)]
    choices = [zero, zero+[(delta, 0)], zero+[(shift, 0)], zero]
    bad = [box.copy() for box in boxes]
    bad[1] = [b+delta, 0, b+w+delta, h]
    return boxes, choices, bad


def run(count, binary, seed, output=None):
    ir, bounds = fixture()
    rng = random.Random(seed)
    counts = Counter()
    times = Counter()
    started = now()
    for start in range(0, count, 500):
        scenes = []
        for i in range(start, min(count, start+500)):
            t = now()
            boxes, choices, bad = scene(rng, i)
            times["generate"] += now()-t
            t = now()
            result = finite_moves(bounds, boxes, choices, 1)
            times["solve"] += now()-t
            t = now()
            negative = audit(bounds, boxes, bad, 1)
            if negative["introduced"] != [(1, 1, 2)] or negative["resolved"] != [(1, 0, 1)]:
                raise RuntimeError("expected a transferred violation")
            counts["blocked_negative"] += 1
            scenes.extend([boxes, bad])
            counts[result["status"]] += 1
            if result["status"] != ("unsat" if i % 2 else "repaired"):
                raise RuntimeError("incorrect finite-domain verdict")
            if "after" in result:
                if not audit(bounds, boxes, result["after"], 1)["accepted"]:
                    raise RuntimeError("repair regression")
                scenes.append(result["after"])
            else:
                # Also cross-check the failed attempt to move both shapes.
                attempt = [[x+a, y+b, u+a, v+b] for (x,y,u,v), domain in zip(boxes, choices)
                           for a,b in [domain[-1]]]
                if audit(bounds, boxes, attempt, 1)["introduced"] != [(2, 2, 3)]:
                    raise RuntimeError("expected obstacle collision")
                scenes.append(attempt)
            times["audit"] += now()-t
            if output:
                print(json.dumps(dict(index=i, ir=ir, layers=["m","m","m","block"],
                                      boxes=boxes, choices=choices, rejected=bad,
                                      audit=negative, result=result)), file=output)
        t = now()
        counts["native_predicates"] += compare(binary, bounds, scenes)
        times["native_with_serialization_and_reference"] += now()-t
    wall = now()-started
    return dict(count=count, seed=seed, counts=counts, seconds=times,
                wall_seconds=wall, scenes_per_second=count/wall)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oneshot", action="store_true")
    parser.add_argument("--native", required=True)
    parser.add_argument("--count", type=int, default=100000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--jsonl", type=argparse.FileType("x"))
    args = parser.parse_args()
    if args.count <= 0:
        parser.error("positive count required")
    with (nullcontext(args.native) if args.oneshot else Worker(args.native)) as backend:
        print(json.dumps(run(args.count, backend, args.seed, args.jsonl), indent=2))
