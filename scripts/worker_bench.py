"""Alternating steady state calls, including compilation and rechecking."""
import os
import sys
from pathlib import Path
from time import perf_counter_ns

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from gate import load_yaml
from gate.analog import AnalogWorker, solve

if __name__ == "__main__":
    scene = load_yaml(root / "examples/analog_joint.yaml")
    samples = [[], []]
    with AnalogWorker(os.environ["ANALOG_SOLVER"]) as worker:
        expected = solve(scene, worker)
        for i in range(200):
            for j in (i % 2, 1 - i % 2):
                start = perf_counter_ns()
                result = solve(scene, worker if j else None)
                samples[j].append((perf_counter_ns() - start) / 1e6)
                if result != expected:
                    raise ValueError("solver mismatch")
    for name, values in zip(["spawn", "worker"], samples):
        values.sort()
        print(name, values[99], values[197], values[-1])
