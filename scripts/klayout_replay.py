"""Independent KLayout Region replay of joint_bench JSONL."""
import argparse
import json
from collections import Counter
import klayout.db as k


def replay(path):
    counts = Counter()
    with open(path) as src:
        for i, line in enumerate(src):
            item = json.loads(line)
            if item["index"] != i:
                raise ValueError("missing record")
            result = item["result"]
            states = [(item["boxes"], (0,1)), (item["rejected"], (1,2))]
            if result["status"] == "repaired":
                states.append((result["after"], None))
            elif result["status"] == "unsat":
                states.append(([[x+a, y+b, u+a, v+b] for (x,y,u,v), domain in
                                zip(item["boxes"], item["choices"]) for a,b in [domain[-1]]], (2,3)))
            else:
                raise ValueError("invalid label")
            w, d, _ = item["ir"]["rules"]
            for boxes, expected in states:
                regions = [k.Region(k.Box(*box)) for box in boxes]
                failed = []
                for j in range(3):
                    a = regions[j]
                    if not a.width_check(w["minimum_dbu"]).is_empty():
                        failed.append((j,))
                    if not (a & regions[3]).is_empty():
                        failed.append((j,3))
                    for h in range(j+1,3):
                        if not (a+regions[h]).space_check(d["minimum_dbu"],False,k.Region.Square).is_empty():
                            failed.append((j,h))
                if failed != ([] if expected is None else [expected]):
                    raise RuntimeError((i, expected, failed))
                counts["states"] += 1
                counts["checks"] += 9
            counts["records"] += 1
    if not counts:
        raise ValueError("empty replay")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl")
    print(json.dumps(replay(parser.parse_args().jsonl)))
