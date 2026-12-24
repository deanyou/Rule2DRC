"""Extract and audit a GDS window. No changes are written to the source."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gate
from gate.window import Window
from gate.native import Worker
from gate.differential import select


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec", type=Path)
    p.add_argument("gds", type=Path)
    p.add_argument("--window", nargs=4, type=int, required=True)
    p.add_argument("--top")
    p.add_argument("--candidates", type=Path)
    p.add_argument("--native")
    args = p.parse_args()
    spec = gate.load_yaml(args.spec)
    scenario = gate.default_scenario_path(args.spec)
    report = gate.run_gate(spec, gate.load_yaml(scenario) if scenario.exists() else None)
    if not report["passed"]:
        p.error(str(report["reasons"]))
    window = Window(args.gds, spec, args.window, args.top)
    candidates = json.loads(args.candidates.read_text()) if args.candidates else []
    if args.candidates and not candidates:
        p.error("empty candidates")
    if candidates and not args.native:
        p.error("--native required for candidate verification")
    with (Worker(args.native) if args.native else nullcontext()) as worker:
        result = select(window, candidates, worker)
        result["native"] = bool(worker)
    print(json.dumps(dict(scene=window.extract(), audit=result)))
    return 2 if result["status"] == "blocked" else 0


if __name__ == "__main__":
    sys.exit(main())
