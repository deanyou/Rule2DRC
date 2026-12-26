"""Check a declared scene or preview edits on a disposable GDS copy."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gate import load_yaml
from gate.analog import solve
from gate.eco import preview

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("scene", type=Path)
p.add_argument("--snapshot", type=Path)
p.add_argument("--live", action="store_true")
p.add_argument("--deck", type=Path)
args = p.parse_args()
scene = load_yaml(args.scene)
if (args.live or args.deck) and not args.snapshot:
    p.error("provide a flat --snapshot")
answer = (
    preview(scene, args.snapshot, args.deck, args.live)
    if args.snapshot
    else solve(scene)
)
print(json.dumps(answer, indent=2))
sys.exit(2 if answer["status"] == "unsat" else 0)
