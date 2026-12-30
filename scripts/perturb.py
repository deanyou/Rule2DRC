"""Deterministic held-in geometry perturbations, one rail per source."""
import argparse
import json
from collections import Counter
from pathlib import Path
import sys
import klayout.db as k

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gate import load_yaml
from gate.window import Window
from gate.automatic import automatic, export_verified
from gate.native import Worker
from gate.differential import differential


def run(args):
    spec = load_yaml(ROOT/"examples/sky130_repair.yaml")
    stats = Counter()
    args.out.mkdir(exist_ok=False)
    with Worker(args.native) as worker, (args.out/"records.jsonl").open("x") as out:
        for line in (args.audit/"report.jsonl").read_text().splitlines():
            row = json.loads(line)
            if row["status"]!="clean":
                continue
            src = args.audit/Path(row["path"]).name
            layout = k.Layout()
            layout.read(str(src))
            cell = layout.top_cell()
            shapes = [s.dup() for s in cell.shapes(layout.layer(67,44)).each()
                      if s.bbox().bottom==2635]
            if not shapes:
                stats["no_row"]+=1
                continue
            shift = 130+5*(len(shapes)%3)
            for s in shapes:
                s.transform(k.Trans(0,shift))
            bad = args.out/("input_"+src.name)
            layout.write(str(bad))
            entry = dict(source=row["path"],shift=shift,cuts=len(shapes),input=bad.name)
            try:
                w = Window(bad,spec,[1,2550,cell.bbox().right-191,3000])
                before = differential(w,w.polys,worker)
                if all(r["klayout"] for r in before):
                    entry.update(status="not_injected")
                else:
                    result = automatic(w,worker,steps=1,cap=8)
                    entry.update(status=result["status"],moves=result.get("moves"),before=before)
                    if result["status"]=="accepted":
                        dest = args.out/("output_"+src.name)
                        export_verified(bad,dest,spec,w,result["moves"],worker)
                        entry.update(output=dest.name,after=result["after"])
            except ValueError as exc:
                entry.update(status="guard",error=str(exc))
            stats[entry["status"]] += 1
            print(json.dumps(entry),file=out)
    return stats


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--native", required=True)
    print(json.dumps(run(parser.parse_args())))
