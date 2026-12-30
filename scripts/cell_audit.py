"""Reproducible GDS corpus audit. Use one pinned cells tree."""
import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gate import load_yaml
from gate.window import Window
from gate.native import Worker
from gate.differential import differential
from gate.automatic import automatic, export_verified


def run(args):
    spec = load_yaml(ROOT/"examples/sky130_repair.yaml")
    probe = load_yaml(ROOT/"examples/sky130_window.yaml")
    stats = Counter()
    args.out.mkdir(exist_ok=False)
    with Worker(args.native) as worker, (args.out/"report.jsonl").open("w") as report:
        for name in args.manifest.read_text().splitlines():
            digest, rel = name.split()
            path = args.cells/rel
            if sha256(path.read_bytes()).hexdigest()!=digest:
                raise ValueError(f"source changed: {rel}")
            entry = dict(path=rel)
            try:
                import klayout.db as k
                layout = k.Layout()
                layout.read(str(path))
                b = layout.top_cell().bbox()
                box = [b.left,b.bottom,b.right,b.top]
                w = Window(path,probe,box)
                entry["probe"] = differential(w,w.polys,worker)
                stats["compared"] += 5
                stats["divergences"] += sum(not r["agree"] for r in entry["probe"])
                w = Window(path,spec,box)
                result = automatic(w,worker,steps=2,cap=32)
                entry["status"] = result["status"]
                if result["status"] in ("accepted","clean"):
                    export_verified(path,args.out/path.name,spec,w,result["moves"],worker)
                    entry["moves"] = result["moves"]
                    stats["verified"] += 1
            except ValueError as exc:
                entry.update(status="guard",error=str(exc))
            stats[entry["status"]] += 1
            print(json.dumps(entry),file=report)
    return stats


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cells",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--manifest",type=Path,default=ROOT/"benchmarks/sky130.sha256")
    p.add_argument("--native",required=True)
    print(json.dumps(run(p.parse_args())))
