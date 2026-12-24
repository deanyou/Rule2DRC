"""Compare one-shot and persistent native verification on identical small requests."""
import argparse
from contextlib import nullcontext
import json
import random
from time import perf_counter
from joint_bench import fixture, scene
from gate.native import Worker, compare


def run(binary):
    _, bounds = fixture()
    rng = random.Random(42)
    frames = [scene(rng, i)[::2] for i in range(1000)]
    results = {}
    for name, backend in [("oneshot", nullcontext(binary)), ("worker", Worker(binary))]:
        with backend as verifier:
            samples = []
            for frame in frames:
                t = perf_counter()
                compare(verifier, bounds, frame)
                samples.append((perf_counter()-t)*1000)
            samples.sort()
            results[name] = {"p50_ms": samples[499], "p99_ms": samples[989],
                             "max_ms": samples[-1], "total_ms": sum(samples)}
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", required=True)
    print(json.dumps(run(parser.parse_args().native), indent=2))
