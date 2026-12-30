"""Two-axis alignment of paired OTA rows using fixed M1 gate landings."""

from collections import Counter
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import klayout.db as k
from .device_eco import cluster, move, read, compare
from .recognize import recognize


def plan(ly):
    idx = ly.layer(68, 20)
    top = ly.top_cell()
    wires = [p.bbox() for p in k.Region(top.shapes(idx)).each() if p.is_box()]
    rows = []
    for inst in top.each_inst():
        name = inst.cell.name
        if not name.startswith("nfet") or inst.bbox().empty():
            continue
        votes = Counter()
        for p in (
            k.Region(inst.cell.begin_shapes_rec(idx))
            .transformed(inst.cplx_trans)
            .each()
        ):
            a = p.bbox()
            if not p.is_box() or a.width() <= a.height():
                continue
            for b in wires:
                if b.height() <= b.width() or not b.overlaps(a):
                    continue
                x = b.left + b.right - a.left - a.right
                y = (
                    b.bottom - a.bottom
                    if b.center().y > a.center().y
                    else b.top - a.top
                )
                if (
                    x % 2 == 0
                    and x % 10 == 0
                    and y % 5 == 0
                    and abs(x) // 2 + abs(y) <= 500
                ):
                    votes[x // 2, y] += 1
        valid = [d for d, n in votes.items() if n >= 3]
        if len(valid) == 1:
            dx, dy = valid[0]
            rows.append((name, inst.bbox().moved(dx, dy), dx, dy))
    pairs = [
        (a, b)
        for a, b in combinations(rows, 2)
        if a[1].left == b[1].left
        and a[1].right == b[1].right
        and a[1].height() == b[1].height()
        and not a[1].touches(b[1])
    ]
    if len(pairs) != 1:
        raise ValueError("ambiguous landing pattern")
    return {name: (x, y) for name, _, x, y in pairs[0]}


def repair(source, sch, dest):
    dest = Path(dest)
    if dest.exists() or dest.suffix != ".gds":
        raise ValueError("new GDS required")
    ly = read(source)
    steps = plan(ly)
    if not any(x or y for x, y in steps.values()):
        raise ValueError("already aligned")
    groups = [cluster(ly, n) for n in steps]
    if any(len(g) < 2 for g in groups) or any(
        i == j for i in groups[0] for j in groups[1]
    ):
        raise ValueError("invalid cluster")
    for group, delta in zip(groups, steps.values()):
        move(group, *delta)
    with TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder) / "candidate.gds"
        ly.write(str(tmp))
        fresh = read(tmp)
        if not k.LayoutDiff().compare(ly, fresh, 0, 0) or plan(fresh) != dict.fromkeys(
            steps, (0, 0)
        ):
            raise ValueError("readback mismatch")
        matched = compare(tmp, sch)["inputs"]
        report = recognize(tmp)
        if len(matched) != 1 or matched[0] not in report["centroids"]:
            raise ValueError("unconfirmed centroid")
        for n in steps:
            box = cluster(fresh, n)[0].bbox()
            for key in ("a", "b"):
                ids = matched[0][key]
                if sum(
                    box.contains(k.Point(*(v // 2 for v in report["devices"][i][-2:])))
                    for i in ids
                ) * 2 != len(ids):
                    raise ValueError("unbalanced fingers")
        os.link(tmp, dest)
    return steps


if __name__ == "__main__":
    import json, sys

    print(json.dumps(repair(*sys.argv[1:])))
