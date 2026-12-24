"""Verify the split and summarize all attempts, including guard failures."""
import json,gzip,sys
from pathlib import Path
from collections import defaultdict,Counter
from math import ceil


def summarize(rows):
    groups=defaultdict(list)
    families={}
    seen=set()
    for r in rows:
        key=r["path"],r["id"]
        if key in seen:
            raise ValueError("duplicate record")
        seen.add(key)
        family=Path(r["path"]).parent.name
        if families.setdefault(family,r["split"])!=r["split"]:
            raise ValueError("family leakage")
        groups[r["split"],r["kind"]].append(r)
        groups["all","all"].append(r)
    print(Counter(families.values()))
    for key,group in sorted(groups.items()):
        times=sorted(r["ms"] for r in group)
        print(*key,len(group),sum(r["status"]=="accepted" for r in group),
              *[times[ceil(len(times)*q/100)-1] for q in (50,95,99,100)])


if __name__=="__main__":
    with gzip.open(sys.argv[1],"rt") as f:
        summarize(map(json.loads,f))
