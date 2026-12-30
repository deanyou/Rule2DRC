"""Flat SKY130 geometric and physical-net candidates, without intent labels."""

from collections import defaultdict
from itertools import combinations
import klayout.db as k


def match(devices):
    from collections import Counter

    degree = Counter(n for device in devices for n in set(device[4]))
    groups = defaultdict(lambda: defaultdict(list))
    for i, (body, w, h, gate, ends, x, y) in enumerate(devices):
        # Gate-strapped dummy and diode-connected fingers are not input pairs.
        if gate in ends:
            continue
        for tail in set(ends):
            groups[body, w, h, tail][gate].append((i, x, y, set(ends) - {tail}))
    pairs = []
    centroids = []
    for (*_, tail), gates in groups.items():
        for a, b in combinations(gates.values(), 2):
            if len(a) != len(b):
                continue
            da = set().union(*(row[3] for row in a))
            db = set().union(*(row[3] for row in b))
            if not da or not db or da & db:
                continue
            row = dict(tail=tail, a=[r[0] for r in a], b=[r[0] for r in b])
            if (
                len(a) == 1
                and degree[tail] <= 3
                and (a[0][1] == b[0][1] or a[0][2] == b[0][2])
            ):
                pairs.append(row)
            if len(a) > 1 and all(
                sum(r[d] for r in a) == sum(r[d] for r in b) for d in (1, 2)
            ):
                centroids.append(row)
    return pairs, centroids


def recognize(path, *, wire_metrics=False):
    ly = k.Layout()
    ly.read(str(path))
    top = ly.top_cell()

    def reg(l, d=20):
        return k.Region(top.begin_shapes_rec(ly.layer(l, d))).merged()

    well, tap, diff, poly = reg(64), reg(65, 44), reg(65), reg(66)
    wells = list(well.each())

    def body(p):
        if (p & well).is_empty():
            return "substrate"
        return next(
            (f"nw{i}" for i, w in enumerate(wells) if (p - k.Region(w)).is_empty()),
            None,
        )

    layers = dict(sd=diff - poly, poly=poly, tap=tap, lic=reg(66, 44))
    links = [(n, "lic") for n in ("sd", "poly", "tap")]
    for i in range(67, 73):
        layers[str(i)] = reg(i)
        if i < 72:
            cut = f"cut{i}"
            layers[cut] = reg(i, 44)
            links.extend([(str(i), cut), (cut, str(i + 1))])
    links.append(("lic", "67"))
    db = k.LayoutToNetlist("TOP", ly.dbu)
    for name, r in layers.items():
        db.register(r, name)
        db.connect(r)
    for a, b in links:
        db.connect(layers[a], layers[b])
    db.extract_netlist()

    def net(layer, p):
        pt = next(p.each_point_hull())
        n = db.probe_net(layers[layer], pt)
        return n.cluster_id if n else None

    pins = {}
    for layer in range(67, 73):
        for shape in top.shapes(ly.layer(layer, 5)).each():
            if shape.is_text():
                pin = shape.text
                n = db.probe_net(layers[str(layer)], k.Point(pin.x, pin.y))
                pins.setdefault(pin.string, set()).add(n.cluster_id if n else None)
    taps = []
    rings = []
    ns, ps = reg(93, 44), reg(94)
    for t in tap.each():
        r = k.Region(t)
        owner = body(r)
        implant = ps if owner == "substrate" else ns
        cuts = layers["lic"].inside(r).inside(layers["67"])
        valid = bool(owner and (r - implant).is_empty() and cuts.size())
        if valid and t.holes() and not r.holes().interacting(diff).is_empty():
            rings.append(len(taps))
        taps.append(
            dict(
                box=str(t.bbox()),
                body=owner,
                contacts=cuts.size(),
                net=net("tap", t) if valid else None,
                holes=t.holes(),
            )
        )
    devices = []
    skipped = 0
    for g in (diff & poly).each():
        r = k.Region(g)
        b = g.bbox()
        ends = [net("sd", p) for p in layers["sd"].interacting(r).each()]
        gate = net("poly", g)
        owner = body(r)
        if (
            not owner
            or not gate
            or len(ends) != 2
            or not all(ends)
            or ends[0] == ends[1]
            or not g.is_box()
        ):
            skipped += 1
            continue
        devices.append(
            (
                owner,
                b.width(),
                b.height(),
                gate,
                ends,
                b.left + b.right,
                b.bottom + b.top,
            )
        )
    pairs, cc = match(devices)
    extra = {}
    if wire_metrics:
        # Equivalent length proxy, in micrometres. Keep all labelled components.
        lengths = {}
        for label, ids in pins.items():
            if None in ids or len(ids) != 1:
                raise ValueError("ambiguous terminal")
            lengths[label] = [
                sum(
                    p.perimeter()
                    for p in layers[str(i)].each()
                    if net(str(i), p) in ids
                )
                * ly.dbu
                / 2
                for i in range(67, 73)
            ]
        extra["lengths_um"] = lengths
    return dict(
        **extra,
        pins={name: list(ids) for name, ids in pins.items()},
        rings=rings,
        taps=taps,
        devices=devices,
        skipped=skipped,
        pairs=pairs,
        centroids=cc,
    )


if __name__ == "__main__":
    import json
    import sys

    print(json.dumps(recognize(sys.argv[1])))
