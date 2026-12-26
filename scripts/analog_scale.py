"""Compare exact optimizers on sixteen independent mandatory translations."""

from pathlib import Path
import os
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gate.analog import solve


def fixture():
    objects = {}
    rules = []
    for i in range(16):
        name = str(i)
        x = i * 10
        objects[name] = dict(
            layer="tap", net="bulk", box=[x, 0, x + 2, 2], moves=[[1, 0]]
        )
        rules.append(
            dict(
                type="tap",
                ids=[name],
                net="bulk",
                layer="tap",
                point=[x + 3, 1],
                max_distance=0,
            )
        )
    return dict(grid=1, objects=objects, rules=rules)


if __name__ == "__main__":
    scene = fixture()
    binary = os.environ["ANALOG_SOLVER"]
    results = []
    for mode in ("", binary):
        os.environ["ANALOG_SOLVER"] = mode
        start = perf_counter()
        result = solve(scene)
        print(
            mode or "python",
            perf_counter() - start,
            result["domain"],
            result.pop("visited", None),
            result["score"],
        )
        results.append(result)
    if results[0] != results[1]:
        raise RuntimeError("solver disagreement")
