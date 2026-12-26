"""Restricted flat Xschem sky130 1v8 MOS comparison, lengths in nm."""

import re
from fractions import Fraction
from pathlib import Path
from collections import Counter
import networkx as nx
from .recognize import recognize


def schematic(path):
    wires = []
    labels = {}
    ports = set()
    mos = []
    data = Path(path).read_text()
    for line in data.splitlines():
        if line.startswith("N "):
            x, y, u, v = map(int, line.split()[1:5])
            if x != u and y != v:
                raise ValueError("diagonal wire")
            wires.append((min(x, u), min(y, v), max(x, u), max(y, v)))
    symbols = re.findall(
        r"^C \{([^}]+)\} (-?\d+) (-?\d+) (\d) (\d) \{([^}]*)", data, re.M
    )
    if len(symbols) != len(re.findall(r"^C ", data, re.M)):
        raise ValueError("unparsed symbol")
    for sym, x, y, rot, flip, attrs in symbols:
        x, y = int(x), int(y)
        attr = dict(re.findall(r"(\w+)=([^\s]+)", attrs))
        if sym.startswith("devices/") and "lab" in attr:
            label = attr["lab"]
            if labels.setdefault((x, y), label) != label:
                raise ValueError("short")
            if "pin.sym" in sym:
                ports.add(label)
            continue
        if not re.fullmatch(r"sky130_fd_pr/[np]fet_01v8.sym", sym) or rot != "0":
            raise ValueError("unsupported symbol " + sym)
        d = 20 if flip == "0" else -20
        nf = int(attr["nf"])
        width = Fraction(attr["W"]) * 1000 / nf
        length = Fraction(attr["L"]) * 1000
        if (
            min(width, length, nf) <= 0
            or width.denominator != 1
            or length.denominator != 1
            or attr["mult"] != "1"
        ):
            raise ValueError("unsupported dimensions")
        mos.append(
            (
                ("pfet" in sym, int(length), int(width)),
                nf,
                [(x - d, y), (x + d, y), (x + d, y - 30), (x + d, y + 30)],
            )
        )
    points = set(labels)
    for x, y, u, v in wires:
        points.update([(x, y), (u, v)])
    for _, _, terms in mos:
        points.update(terms)
    graph = nx.Graph()
    graph.add_nodes_from(points)
    for x, y, u, v in wires:
        for a, b in points:
            if x <= a <= u and y <= b <= v:
                graph.add_edge((x, y), (a, b))
    names = {}
    for n, part in enumerate(nx.connected_components(graph)):
        labs = {labels[p] for p in part if p in labels}
        if len(labs) > 1:
            raise ValueError("shorted labels")
        name = next(iter(labs), f"@{n}")
        names.update(dict.fromkeys(part, name))
    return ports, [
        (kind, *[names[t] for t in terms]) for kind, nf, terms in mos for _ in range(nf)
    ]


def compare(path, sch, inputs=("Vp", "Vn")):
    import klayout.db as k

    layout = k.Layout()
    layout.read(str(path))
    if layout.dbu != 0.001:
        raise ValueError("need nm DBU")
    ports, reference = schematic(sch)
    r = recognize(path)
    if not reference or r["skipped"] or set(r["pins"]) != ports:
        raise ValueError("incomplete ports or channels")
    pins = {}
    for label, ids in r["pins"].items():
        if len(ids) != 1 or None in ids or ids[0] in pins:
            raise ValueError("ambiguous pin")
        pins[ids[0]] = label
    bulk = {}
    for t in r["taps"]:
        if t["net"] is None or bulk.setdefault(t["body"], t["net"]) != t["net"]:
            raise ValueError("ambiguous bulk")
    actual = []
    for body, l, w, g, sd, _, _ in r["devices"]:
        if body not in bulk:
            raise ValueError("open bulk")
        actual.append(
            (
                (body != "substrate", l, w),
                *[pins.get(i, i) for i in (g, bulk[body], *sd)],
            )
        )

    # Collapse parallel identical fingers to avoid factorial permutations.
    def graph(rows):
        graph = nx.MultiGraph()
        for i, ((kind, g, b, ends), count) in enumerate(
            Counter(
                (k, g, b, tuple(sorted((s, d), key=str))) for k, g, b, s, d in rows
            ).items()
        ):
            node = ("mos", i)
            graph.add_node(node, key=(kind, count))
            for role, n in zip("GBSS", (g, b, *ends)):
                graph.add_node(n, key=n if n in ports else None)
                graph.add_edge(node, n, role=role)
        return graph

    if not nx.is_isomorphic(
        graph(actual),
        graph(reference),
        node_match=lambda a, b: a == b,
        edge_match=lambda a, b: Counter(x["role"] for x in a.values())
        == Counter(x["role"] for x in b.values()),
    ):
        raise ValueError("LVS mismatch")
    groups = []
    for group in r["pairs"] + r["centroids"]:
        gates = {actual[i][1] for i in group["a"] + group["b"]}
        if gates == set(inputs) and group["tail"] not in pins:
            groups.append(group)
    return dict(fingers=len(actual), inputs=groups)
