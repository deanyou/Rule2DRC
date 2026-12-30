"""Apply a gated YAML rule set to one JSON scene. Output a proposal only."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gate
from gate.joint import bindings, solve_joint
from gate.native import compare
from rule_ir import compile_ir


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec", type=Path)
    p.add_argument("scene", type=Path)
    p.add_argument("--native", required=True)
    args = p.parse_args()
    spec = gate.load_yaml(args.spec)
    path = gate.default_scenario_path(args.spec)
    report = gate.run_gate(spec, gate.load_yaml(path) if path.exists() else None)
    if not report["passed"]:
        p.error(str(report["reasons"]))
    ir = compile_ir(spec)
    scene = json.loads(args.scene.read_text())
    hosts = {}
    for rule, inner, outer in scene.get("hosts", []):
        if (rule, inner) in hosts:
            p.error("duplicate enclosure host")
        hosts[rule, inner] = outer
    layers, boxes = scene["layers"], scene["boxes"]
    result = solve_joint(ir, layers, boxes, scene["modes"], hosts=hosts, limit=scene.get("limit"))
    states = [boxes]
    if "after" in result:
        states.append(result["after"])
    try:
        result["native_predicates"] = compare(args.native, bindings(ir, layers, hosts), states)
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        p.error(str(error))
    print(json.dumps(result))
    return 0 if result["status"] in ("clean", "repaired") else 2


if __name__ == "__main__":
    sys.exit(main())
