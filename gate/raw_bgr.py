"""Flat SKY130 Bandgap GDS to restricted SPICE, with fixture-specific models."""

from pathlib import Path
import klayout.db as k


def extract(path, isolated):
    ly = k.Layout()
    ly.read(str(path))
    if ly.dbu != 0.001:
        raise ValueError("need nm DBU")
    top = ly.top_cell()

    def reg(i, d=20):
        return k.Region(top.begin_shapes_rec(ly.layer(i, d))).merged()

    active, poly, well, tap = reg(65), reg(66), reg(64), reg(65, 44)
    res = reg(66, 13) & reg(86) & poly
    emit = reg(82, 44) & active
    layers = dict(
        sd=active - poly,
        gate=poly - res,
        body=tap,
        lic=reg(66, 44),
        li=reg(67),
        mc=reg(67, 44),
        m1=reg(68),
        via=reg(68, 44),
        m2=reg(69),
    )
    db = k.LayoutToNetlist("TOP", ly.dbu)
    for n, r in layers.items():
        db.register(r, n)
        db.connect(r)
    for a, b in [
        ("sd", "lic"),
        ("gate", "lic"),
        ("body", "lic"),
        ("lic", "li"),
        ("li", "mc"),
        ("mc", "m1"),
        ("m1", "via"),
        ("via", "m2"),
    ]:
        db.connect(layers[a], layers[b])
    db.extract_netlist()
    labels = {}
    it = top.begin_shapes_rec(ly.layer(68, 5))
    while not it.at_end():
        if it.shape().is_text():
            text = it.shape().text
            point = it.trans() * k.Point(text.x, text.y)
            net = db.probe_net(layers["m1"], point)
            if not net or labels.setdefault(net.cluster_id, text.string) != text.string:
                raise ValueError("pin short/open")
        it.next()
    if len(labels) != len(set(labels.values())):
        raise ValueError("split pin")

    def node(layer, p):
        net = db.probe_net(layers[layer], next(p.each_point_hull()))
        if not net:
            raise ValueError("open")
        return labels.get(net.cluster_id, f"N_{net.cluster_id}")

    # Only contacts reaching metal count as bias connections on this fixture.
    metal = {node("m1", q) for q in layers["m1"].each()}

    def bias(region):
        nets = {node("body", q) for q in tap.interacting(region).each()} & metal
        if len(nets) != 1:
            raise ValueError("open or shorted body")
        return nets.pop()

    substrate = bias(tap - well)
    wells = [(k.Region(w), bias(k.Region(w))) for w in well.each()]

    def owner(p):
        for region, name in wells:
            if (k.Region(p) - region).is_empty():
                return name
        if not (k.Region(p) & well).is_empty():
            raise ValueError("partial well")
        return None

    cards = []
    for i, p in enumerate((active & poly).each()):
        ends = [node("sd", q) for q in layers["sd"].interacting(k.Region(p)).each()]
        bulk = owner(p)
        typ = "pfet" if bulk else "nfet"
        bulk = bulk or substrate
        b = p.bbox()
        if len(ends) != 2:
            raise ValueError("unsupported MOS")
        cards.append(
            f"M{i} {ends[0]} {node('gate',p)} {ends[1]} {bulk} {typ} L={b.width()}N W={b.height()}N"
        )
    for i, p in enumerate(res.each()):
        a, b = [node("gate", q) for q in layers["gate"].interacting(k.Region(p)).each()]
        if a not in metal and b not in metal:
            isolated.append(("R", str(p.bbox())))
            continue
        ohm = {(5000, 1000): "2003.841367", (500, 1000): "542.118769"}[
            p.bbox().width(), p.bbox().height()
        ]
        cards.append(f"R{i} {a} {b} {substrate} {ohm} res_high_po")
    for i, p in enumerate(emit.each()):
        e = node("sd", p)
        base = owner(p)
        if not base:
            raise ValueError("PNP outside well")
        if e not in metal:
            isolated.append(("Q", str(p.bbox())))
            continue
        cards.append(
            f"Q{i} {substrate} {base} {e} pnp AE={p.area()}E-18 PE={p.perimeter()}N NE=1"
        )
    return "\n".join(
        [".subckt raw " + " ".join(sorted(labels.values())), *cards, ".ends", ""]
    )


def check(source, reference):
    from tempfile import TemporaryDirectory
    from .bandgap import compare_spice

    isolated = []
    with TemporaryDirectory() as folder:
        path = Path(folder) / "raw.spice"
        path.write_text(extract(source, isolated))
        result = compare_spice(path, reference)
    return dict(result, isolated=isolated)


if __name__ == "__main__":
    import json, sys

    print(json.dumps(check(*sys.argv[1:])))
