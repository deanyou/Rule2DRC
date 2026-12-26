"""Single flat SKY130 SPICE subcircuit. Preserve labelled nets and terminal roles."""

from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
import networkx as nx


def value(s):
    scale = {"P": "1e-12", "U": "1e-6", "N": "1e-9", "F": "1e-15", "K": "1e3"}
    n = Decimal(s[:-1]) * Decimal(scale[s[-1]]) if s[-1] in scale else Decimal(s)
    if not n.is_finite() or n <= 0:
        raise ValueError("invalid device value")
    return n


def parse(path):
    pins = []
    names = set()
    mos = Counter()
    bj = defaultdict(Counter)
    caps = Counter()
    resist = []
    used = Counter()
    closed = False
    for line in Path(path).read_text().upper().replace("\n+", " ").splitlines():
        tokens = line.split()
        if not tokens or tokens[0].startswith("*"):
            continue
        name, *t = tokens
        if name == ".SUBCKT" and not pins:
            pins = t[1:]
            continue
        if not pins or closed:
            raise ValueError("expected single subcircuit")
        if name == ".ENDS":
            closed = True
            continue
        if name in names:
            raise ValueError("duplicate device")
        names.add(name)
        kind = name[0]

        def attrs(fields):
            pairs = dict(x.split("=") for x in fields)
            if len(pairs) != len(fields):
                raise ValueError("duplicate attribute")
            return pairs

        if kind == "R":
            a, b, bulk, r, model = t
            resist.append((a, b, bulk, model, value(r)))
            used[bulk] += 1
        elif kind == "M":
            d, g, s, b, model, *fields = t
            p = attrs(fields)
            if set(p) - set("L W M AS AD PS PD".split()):
                raise ValueError("unsupported MOS parameter")
            m = int(p.get("M", 1))
            if m < 1:
                raise ValueError("invalid multiplicity")
            mos[model, value(p["L"]), value(p["W"]), g, b, *sorted([d, s])] += m
            used.update([d, g, s, b])
        elif kind == "Q":
            c, b, e, model, *fields = t
            p = attrs(fields)
            if set(p) - set("AE PE NE AB PB AC PC".split()):
                raise ValueError("unsupported BJT parameter")
            for k in ("AE", "PE", "NE"):
                bj[model, c, b, e][k] += value(p[k])
            used.update([c, b, e])
        elif kind == "C":
            a, b, v = t
            caps[tuple(sorted((a, b)))] += value(v)
            used.update([a, b])
        else:
            raise ValueError("unsupported element " + name)
    if not names or not closed:
        raise ValueError("empty or incomplete circuit")
    used.update(pins)
    while True:
        nodes = defaultdict(list)
        for i, (a, b, *_) in enumerate(resist):
            nodes[a].append(i)
            nodes[b].append(i)
        for n, ids in nodes.items():
            if used[n] or len(set(ids)) != 2 or len(ids) != 2:
                continue
            i, j = ids
            a, b, bulk, model, r = resist[i]
            x, y, h, m, v = resist[j]
            if (bulk, model) != (h, m):
                continue
            resist[i] = (b if a == n else a, y if x == n else x, bulk, model, r + v)
            resist.pop(j)
            break
        else:
            break
    graph = nx.MultiGraph()

    def add(key, roles, terms):
        dev = len(graph)
        graph.add_node(dev, key=key)
        for role, n in zip(roles, terms):
            graph.add_node(n, key=None)
            graph.add_edge(dev, n, role=role)

    for (model, l, w, g, b, d, s), m in mos.items():
        add(("M", model, l, w, m), "GBSS", [g, b, d, s])
    for (model, c, b, e), p in bj.items():
        add(("Q", model, p["AE"], p["PE"], p["NE"]), "CBE", [c, b, e])
    for a, b, bulk, model, r in resist:
        add(("R", model, r.quantize(Decimal(".01"))), "TTB", [a, b, bulk])
    for ends, v in caps.items():
        add(("C", v), "TT", ends)
    return graph, set(pins), len(names)


def compare_spice(layout, reference):
    a, labels, raw = parse(layout)
    b, ports, _ = parse(reference)
    if not ports <= labels:
        raise ValueError("missing port")
    for n in labels:
        if n not in a or n not in b:
            raise ValueError("missing labelled net " + n)
        a.nodes[n]["key"] = b.nodes[n]["key"] = n
    if not nx.is_isomorphic(
        a,
        b,
        node_match=lambda x, y: x == y,
        edge_match=lambda x, y: Counter(e["role"] for e in x.values())
        == Counter(e["role"] for e in y.values()),
    ):
        raise ValueError("netlist mismatch")
    return dict(
        raw=raw,
        nets=sum(isinstance(n, str) for n in a),
        devices=sum(isinstance(n, int) for n in a),
    )


def audit(root):
    """Bind upstream KLayout device cards to physical marker centers."""
    import re
    import klayout.db as k

    root = Path(root)
    extracted = root / "bandgap_core_routed.extract.spice"
    result = compare_spice(extracted, root / "reference.spice")
    ly = k.Layout()
    ly.read(str(root / "bandgap_core_routed.gds"))
    if ly.dbu != 0.001:
        raise ValueError("expected nm DBU")

    def reg(n, d=20):
        return k.Region(ly.top_cell().begin_shapes_rec(ly.layer(n, d)))

    regions = {
        "M": reg(65) & reg(66),
        "Q": reg(82, 44) & reg(65),
        "R": reg(66, 13) & reg(86) & reg(66),
    }
    boxes = {}
    for kind, region in regions.items():
        for p in region.each():
            b = p.bbox()
            key = kind, b.center().x, b.center().y
            if key in boxes or not p.is_box():
                raise ValueError("ambiguous marker")
            boxes[key] = b
    seen = Counter()
    for idx, x, y, line in re.findall(
        r"^\* device instance (\$\d+) r0 \*1 ([-.\d]+),([-.\d]+) \w+\n([MQR].*)$",
        extracted.read_text(),
        re.M,
    ):
        kind = line[0]
        if line.split()[0] != kind + idx:
            raise ValueError("device index mismatch")
        box = boxes.pop((kind, Decimal(x) * 1000, Decimal(y) * 1000), None)
        if box is None:
            raise ValueError("missing marker")
        params = dict(f.split("=") for f in line.split() if "=" in f)
        if kind == "M" and sorted([box.width(), box.height()]) != sorted(
            value(params[k]) * 10**9 for k in ("L", "W")
        ):
            raise ValueError("channel dimension mismatch")
        if kind == "Q" and box.area() != value(params["AE"]) * 10**18:
            raise ValueError("emitter mismatch")
        seen[kind] += 1
    if sum(seen.values()) != result["raw"]:
        raise ValueError("incomplete device map")
    return dict(
        result, located=dict(seen), unassigned=dict(Counter(key[0] for key in boxes))
    )


if __name__ == "__main__":
    import json, sys

    print(json.dumps(audit(sys.argv[1])))
