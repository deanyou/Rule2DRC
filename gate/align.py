"""Align a selected OTA input row to a stationary peer without golden GDS."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import klayout.db as k
from .device_eco import read, cluster, move, compare


def align(source, sch, destination, moving, anchor, grid=5, budget=500):
    dest = Path(destination)
    if dest.exists() or dest.suffix != ".gds" or type(grid) != int or grid <= 0:
        raise ValueError("need new GDS and positive grid")
    layout = read(source)
    items = cluster(layout, moving)
    fixed = cluster(layout, anchor)
    a, b = items[0].bbox(), fixed[0].bbox()
    if (
        a.width() != b.width()
        or a.height() != b.height()
        or not (a.top < b.bottom or b.top < a.bottom)
    ):
        raise ValueError("need two disjoint matched rows")
    dx = b.left - a.left
    if not 0 < abs(dx) <= budget or dx % grid or len(items) < 2:
        raise ValueError("no legal alignment")
    move(items, dx, 0)
    with TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder) / "aligned.gds"
        layout.write(str(tmp))
        fresh = read(tmp)
        if not k.LayoutDiff().compare(layout, fresh, 0, 0):
            raise ValueError("readback mismatch")
        result = compare(tmp, sch)
        if len(result["inputs"]) != 1:
            raise ValueError("unconfirmed input pair")
        from .recognize import recognize

        report = recognize(tmp)
        group = result["inputs"][0]
        if group not in report["centroids"]:
            raise ValueError("missing common centroid")
        for row in (cluster(fresh, moving), cluster(fresh, anchor)):
            box = row[0].bbox()
            for side in ("a", "b"):
                count = 0
                for i in group[side]:
                    x, y = report["devices"][i][-2:]
                    count += box.contains(k.Point(x // 2, y // 2))
                if 2 * count != len(group[side]):
                    raise ValueError("unbalanced input row")
        os.link(tmp, dest)
    return dict(delta=[dx, 0], vias=len(items) - 1, **result)


def detect(layout, budget=500):
    """Find the sole equal-size row pair with a stationary M1 landing consensus."""
    from collections import Counter
    from itertools import combinations

    top = layout.top_cell()
    idx = layout.layer(68, 20)
    wires = [p.bbox() for p in k.Region(top.shapes(idx)).each() if p.is_box()]
    rows = {}
    for inst in top.each_inst():
        name = inst.cell.name
        if not name.startswith(("nfet", "pfet")) or inst.bbox().empty():
            continue
        if name in rows or inst.is_regular_array():
            raise ValueError("ambiguous master")
        pads = k.Region(inst.cell.begin_shapes_rec(idx)).transformed(inst.cplx_trans)
        votes = Counter()
        for p in pads.each():
            a = p.bbox()
            if not p.is_box() or a.width() <= a.height():
                continue
            for b in wires:
                if b.height() <= b.width() or not b.overlaps(a):
                    continue
                delta = b.left + b.right - a.left - a.right
                if delta % 2 == 0 and abs(delta) <= 2 * budget:
                    votes[delta // 2] += 1
        winners = [d for d, c in votes.items() if c >= 3]
        rows[name] = (inst.bbox(), winners)
    hits = []
    for a, b in combinations(rows, 2):
        x, u = rows[a]
        y, v = rows[b]
        if (
            (x.width(), x.height()) != (y.width(), y.height())
            or len(u) != 1
            or len(v) != 1
        ):
            continue
        if x.left + u[0] != y.left + v[0] or bool(u[0]) == bool(v[0]):
            continue
        hits.append((a, b) if u[0] else (b, a))
    if len(hits) != 1:
        raise ValueError("no unique displaced row")
    return hits[0]


def auto_align(source, sch, destination):
    moving, anchor = detect(read(source))
    result = align(source, sch, destination, moving, anchor)
    return dict(result, moving=moving, anchor=anchor)


if __name__ == "__main__":
    import argparse, json

    p = argparse.ArgumentParser(description=__doc__)
    for key in ["source", "sch", "destination"]:
        p.add_argument(key)
    p.add_argument("rows", nargs="*")
    args = p.parse_args()
    if len(args.rows) not in (0, 2):
        p.error("specify both rows or neither")
    print(
        json.dumps(
            (align if args.rows else auto_align)(
                args.source, args.sch, args.destination, *args.rows
            )
        )
    )
