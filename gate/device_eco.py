"""Restore a rigid scalar device cluster against an LVS-checked layout."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import klayout.db as k
from .analog_lvs import compare


def read(path):
    ly = k.Layout()
    ly.read(str(path))
    if ly.dbu != 0.001 or ly.top_cell() is None:
        raise ValueError("need unique top, 1 nm DBU")
    return ly


def cluster(layout, master):
    instances = list(layout.top_cell().each_inst())
    matches = [i for i in instances if i.cell.name == master]
    if len(matches) != 1 or matches[0].is_regular_array():
        raise ValueError("need a unique scalar device")
    device = matches[0]
    required = [(65, 20), (66, 20), (66, 44), (67, 20), (67, 44), (68, 20)]
    if any(
        k.Region(device.cell.begin_shapes_rec(layout.layer(*pair))).is_empty()
        for pair in required
    ):
        raise ValueError("missing device layers")
    region = device.bbox()
    vias = [
        i
        for i in instances
        if i.cell.name.startswith("vias_gen")
        and not i.bbox().empty()
        and (i.bbox() & region) == i.bbox()
    ]
    if any(i.is_regular_array() for i in vias):
        raise ValueError("array membership ambiguous")
    return [device] + vias


def move(items, dx, dy):
    for inst in items:
        inst.transform(k.Trans(dx, dy))


def restore(reference, source, sch, destination, master=None, grid=5, budget=500):
    dest = Path(destination)
    if dest.exists() or dest.suffix != ".gds" or type(grid) != int or grid <= 0:
        raise ValueError("need new GDS destination and positive grid")
    golden = read(reference)
    layout = read(source)
    if master is None:

        def placements(ly):
            result = {}
            for inst in ly.top_cell().each_inst():
                if inst.cell.name.startswith(("nfet", "pfet")):
                    result.setdefault(inst.cell.name, []).append(str(inst.cplx_trans))
            return {k: sorted(v) for k, v in result.items()}

        ref, cur = placements(golden), placements(layout)
        changed = [key for key in ref if ref[key] != cur.get(key)]
        if set(ref) != set(cur) or len(changed) != 1:
            raise ValueError("need one displaced MOS master")
        master = changed[0]
    target = cluster(golden, master)
    items = cluster(layout, master)
    a, b = target[0].bbox(), items[0].bbox()
    dx, dy = a.left - b.left, a.bottom - b.bottom
    if (
        not 0 < abs(dx) + abs(dy) <= budget
        or dx % grid
        or dy % grid
        or len(items) != len(target)
    ):
        raise ValueError("invalid cluster displacement")
    expected = compare(reference, sch)
    if len(expected["inputs"]) != 1:
        raise ValueError("unconfirmed input matching")
    move(items, dx, dy)
    if not k.LayoutDiff().compare(golden, layout, 0, 0):
        raise ValueError("unrelated change or incomplete movement")
    with TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder) / "restored.gds"
        layout.write(str(tmp))
        fresh = read(tmp)
        if (
            not k.LayoutDiff().compare(golden, fresh, 0, 0)
            or compare(tmp, sch) != expected
        ):
            raise ValueError("failed geometry or LVS readback")
        os.link(tmp, dest)
    return dict(master=master, delta=[dx, dy], vias=len(items) - 1, **expected)


if __name__ == "__main__":
    import argparse, json

    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["reference", "source", "sch", "destination"]:
        parser.add_argument(arg, type=Path)
    parser.add_argument("--master")
    print(json.dumps(restore(**vars(parser.parse_args()))))
