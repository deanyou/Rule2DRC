"""Emit JSONL only for gate-accepted specs."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gate
from gate.repair import samples
from rule_ir import compile_ir


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--per-rule", type=int, default=1)
    args = parser.parse_args()
    if args.per_rule < 1:
        parser.error("expected positive --per-rule")
    try:
        spec = gate.load_yaml(args.spec)
        path = gate.default_scenario_path(args.spec)
        scenario = gate.load_yaml(path) if path.exists() else None
        report = gate.run_gate(spec, scenario)
        if not report["passed"]:
            parser.error(str(report["reasons"]))
        for sample in samples(compile_ir(spec), args.per_rule):
            print(json.dumps(sample, sort_keys=True))
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
