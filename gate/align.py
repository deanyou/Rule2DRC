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


if __name__ == "__main__":
    import argparse, json

    p = argparse.ArgumentParser(description=__doc__)
    for key in ["source", "sch", "destination", "moving", "anchor"]:
        p.add_argument(key)
    print(json.dumps(align(**vars(p.parse_args()))))
