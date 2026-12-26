"""GDS DBU polygon windows with immutable external context and physical net guards."""
from collections import defaultdict
from fractions import Fraction

import klayout.db as k
from rule_ir import compile_ir


def nearby(ids, boxes):
    active = []
    for i in sorted(ids, key=lambda i: boxes[i].left):
        box = boxes[i]
        active = [j for j in active if boxes[j].right >= box.left]
        for j in active:
            if boxes[j].touches(box):
                yield j,i
        active.append(i)




def region(polys):
    out = k.Region()
    for poly in polys:
        out.insert(poly)
    return out.merged()


def rects(poly):
    if not poly.is_rectilinear():
        raise ValueError("Manhattan decomposition required for independent checks")
    if poly.is_box():
        return [poly.bbox()]
    return [part.bbox() for part in poly.decompose_trapezoids()]


def topology(layers, polys, vias, pins):
    """Return stable partitions plus cut landings and label ownership."""
    groups = defaultdict(list)
    for i, layer in enumerate(layers):
        groups[layer].append(i)
    parent = list(range(len(polys)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def link(i, j):
        a, b = sorted((root(i), root(j)))
        parent[b] = a

    boxes = [p.bbox() for p in polys]
    simple = [p.is_box() for p in polys]
    for layer, ids in groups.items():
        for i, j in nearby(ids, boxes):
            if simple[i] and simple[j]:
                if layer in vias:
                    raise ValueError("touching via cuts")
                a,b=boxes[i],boxes[j]
                if min(a.right,b.right)==max(a.left,b.left) and min(a.top,b.top)==max(a.bottom,b.bottom):
                    raise ValueError("ambiguous point contact")
                link(i,j)
                continue
            if not k.Region(polys[i]).interacting(k.Region(polys[j])).is_empty():
                if layer in vias:
                    raise ValueError("touching via cuts")
                # A corner contact alone is not a reliable electrical connection.
                union = region([polys[i], polys[j]])
                union.min_coherence = True
                if union.merged().size() != 1:
                    raise ValueError("ambiguous point contact")
                link(i, j)
    contacts = {}
    for cut, sides in vias.items():
        for i in groups[cut]:
            for side in sides:
                hits = [j for j in groups[side] if boxes[i].overlaps(boxes[j])
                        and ((simple[i] and simple[j]) or not (k.Region(polys[i]) & k.Region(polys[j])).is_empty())]
                if not hits:
                    raise ValueError(f"open cut {i} on {side}")
                for j in hits:
                    link(i, j)
                contacts[i, side] = tuple(hits)
    owners = {}
    labels = {}
    for layer, point, name in pins:
        hits = {root(i) for i in groups[layer] if polys[i].inside(point)}
        if len(hits) != 1:
            raise ValueError(f"unattached or ambiguous pin {name}")
        net = hits.pop()
        if labels.setdefault(net, name) != name:
            raise ValueError("short between named nets")
        owners[layer, point.x, point.y, name] = net
    return tuple(root(i) for i in parent), contacts, owners, labels


def inside(box, area):
    return (area.left <= box.left and area.right >= box.right and
            area.bottom <= box.bottom and area.top >= box.top)


class Window:
    def __init__(self, path, spec, bbox, top=None, *, decoded=None, snapshot=False):
        layout = decoded if decoded is not None else k.Layout()
        if decoded is None:
            from pathlib import Path
            src = Path(path)
            if snapshot and src.suffix.lower()==".gds" and src.stat().st_size <= 262144:
                self._source = src.read_bytes()
                layout.read_bytes(self._source)
                self._layout = layout
            else:
                layout.read(str(path))
        cell = layout.cell(top) if top else layout.top_cell()
        if cell is None:
            raise ValueError("select a unique top cell")
        self.top = cell.name
        self.ir = compile_ir(spec)
        if Fraction(str(layout.dbu))*1000 != Fraction(str(self.ir["dbu_nm"])):
            raise ValueError("spec DBU and GDS DBU disagree")
        if len(bbox) != 4 or any(type(n) is not int for n in bbox) or bbox[0]>=bbox[2] or bbox[1]>=bbox[3]:
            raise ValueError("invalid DBU window")
        self.box = k.Box(*bbox)
        self.layers, self.polys, self.pins = [], [], []
        self.vias = spec.get("vias", {})
        for cut, sides in self.vias.items():
            if (cut not in spec["layers"] or len(sides) != 2 or len(set(sides)) != 2
                    or any(s not in spec["layers"] or s in self.vias for s in sides)):
                raise ValueError("invalid via stack")
        if len({tuple(v) for v in spec["layers"].values()}) != len(spec["layers"]):
            raise ValueError("aliased drawing layers")
        for layer, pair in spec["layers"].items():
            idx = layout.find_layer(*pair)
            if idx is None:
                continue
            it = cell.begin_shapes_rec(idx)
            while not it.at_end():
                shape = it.shape()
                if shape.is_polygon() or shape.is_box() or shape.is_path() or shape.is_simple_polygon():
                    poly = shape.polygon.transformed(it.trans())
                    if not poly.is_rectilinear() or poly.area() <= 0:
                        raise ValueError("expected nonempty Manhattan polygon")
                    self.layers.append(layer)
                    self.polys.append(poly)
                elif not shape.is_text():
                    raise ValueError("unsupported drawing primitive")
                it.next()
        for layer, pair in spec.get("labels", {}).items():
            if layer not in spec["layers"]:
                raise ValueError("unknown label target")
            idx = layout.find_layer(*pair)
            if idx is None:
                continue
            it = cell.begin_shapes_rec(idx)
            while not it.at_end():
                s = it.shape()
                if s.is_text():
                    self.pins.append((layer, it.trans()*k.Point(s.text.x, s.text.y), s.text.string))
                it.next()
        self.original = topology(self.layers, self.polys, self.vias, self.pins)
        self.local = [i for i,p in enumerate(self.polys) if p.bbox().touches(self.box)
                      and (inside(p.bbox(),self.box) or p.is_box() or
                           not k.Region(p).interacting(k.Region(self.box)).is_empty())]
        if not self.local:
            raise ValueError("empty window")

    def merged(self, polys):
        nets = defaultdict(list)
        for i, p in enumerate(polys):
            nets[self.layers[i], self.original[0][i]].append(p)
        return {key: region(group) for key, group in nets.items()}

    def extract(self):
        nets, _, _, names = self.original
        return dict(via_arrays=self.arrays(), top=self.top, dbu_nm=self.ir["dbu_nm"], window=str(self.box),
                    objects=[dict(id=i, layer=self.layers[i], net=nets[i], name=names.get(nets[i]),
                                  locked=not inside(self.polys[i].bbox(), self.box),
                                  polygon=str(self.polys[i])) for i in self.local],
                    merged=[dict(layer=layer, net=net, polygon=str(p))
                            for (layer,net), reg in self.merged(self.polys).items()
                            for p in reg.each() if p.bbox().touches(self.box)])

    def propose(self, moves, worker=None):
        from .native import Worker
        polys = self.polys.copy()
        touched = set()
        for move in moves:
            dx, dy = move["delta"]
            if any(type(v) is not int or v % self.ir["grid_dbu"] for v in (dx,dy)):
                raise ValueError("off-grid translation")
            if not move["ids"]:
                raise ValueError("empty group")
            for i in move["ids"]:
                if type(i) is not int or i in touched or i not in self.local:
                    raise ValueError("invalid or repeated object")
                touched.add(i)
                if "edge" in move:
                    from .edges import edit
                    if self.layers[i] in self.vias:
                        raise ValueError("cut resizing forbidden")
                    if isinstance(worker, Worker) and polys[i].is_box():
                        polys[i] = worker.edit_box(polys[i],move["edge"],dx,dy)
                    else:
                        polys[i] = edit(polys[i],move["edge"],dx,dy)
                else:
                    polys[i] = polys[i].moved(dx, dy)
                if any(not inside(p.bbox(), self.box) for p in (self.polys[i], polys[i])):
                    raise ValueError("boundary object locked")
        for array in self.arrays():
            offsets = {(polys[i].bbox().left-self.polys[i].bbox().left,
                        polys[i].bbox().bottom-self.polys[i].bbox().bottom)
                       for i in array["ids"]}
            if len(offsets) != 1:
                raise ValueError("via array must move rigidly")
        if isinstance(worker, Worker):
            rows = []
            groups = defaultdict(list)
            for i, layer in enumerate(self.layers):
                if self.polys[i].is_box() and polys[i].is_box():
                    groups[layer].append(i)
            def coords(i):
                return " ".join(str(v) for b in (self.polys[i].bbox(),polys[i].bbox())
                                for v in (b.left,b.bottom,b.right,b.top))
            for cut,sides in self.vias.items():
                for side in sides:
                    changed = touched.intersection(groups[side])
                    for i in groups[cut]:
                        hosts = groups[side] if i in touched else changed
                        if hosts:
                            rows.append("landing "+coords(i)+" "+" ".join(map(coords,hosts)))
            if rows and not worker.landings(rows):
                raise ValueError("changed connectivity, via landing or pin")
        if topology(self.layers, polys, self.vias, self.pins) != self.original:
            raise ValueError("changed connectivity, via landing or pin")
        return polys

    def arrays(self):
        if not hasattr(self,"_arrays"):
            self._arrays = self._find_arrays()
        return [dict(r,ids=list(r["ids"]),pitch=list(r["pitch"])) for r in self._arrays]

    def _find_arrays(self):
        """Regular cut grids with common landing shapes, including 1xN rows."""
        groups = defaultdict(list)
        for i, layer in enumerate(self.layers):
            if layer not in self.vias:
                continue
            box = self.polys[i].bbox()
            if not self.polys[i].is_box():
                continue
            sides = tuple(self.original[1][i, s] for s in self.vias[layer])
            groups[layer, sides, box.width(), box.height()].append(i)
        result = []
        for (layer, _, _, _), ids in groups.items():
            if len(ids) < 2 or not set(ids).intersection(self.local):
                continue
            boxes = [self.polys[i].bbox() for i in ids]
            xs = sorted({p.left for p in boxes})
            ys = sorted({p.bottom for p in boxes})
            def pitches(axis):
                return {v-u for u,v in zip(axis, axis[1:])}
            if len(xs)*len(ys) == len(ids) and max(len(pitches(xs)),len(pitches(ys))) <= 1:
                result.append(dict(layer=layer, ids=ids, columns=len(xs), rows=len(ys),
                                   pitch=[next(iter(pitches(a)),0) for a in (xs,ys)]))
        return result
