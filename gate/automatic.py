"""Local grid proposals and non-destructive, read-back checked hierarchical exports."""
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import klayout.db as k
from .window import Window, inside, region
from .differential import differential, select


def candidates(w, failed, steps, cap):
    affected = set()
    for rule in w.ir["rules"]:
        if rule["index"] in failed:
            affected.add(rule["layer"])
            if rule["other_layer"]:
                affected.add(rule["other_layer"])
    arrays = {i:tuple(a["ids"]) for a in w.arrays() for i in a["ids"]}
    groups = set()
    for i in w.local:
        if w.layers[i] in affected:
            group = arrays.get(i,(i,))
            if all(inside(w.polys[j].bbox(),w.box) for j in group):
                groups.add(group)
    groups = sorted(groups,key=lambda g:(w.layers[g[0]] not in w.vias,g))
    if not groups:
        return
    count = 0
    for step in range(1,steps+1):
        d = step*w.ir["grid_dbu"]
        for g in groups:
            for x,y in ((d,0),(-d,0),(0,d),(0,-d)):
                yield [{"ids":list(g),"delta":[x,y]}]
                count += 1
                if count >= cap:
                    return
        for g,h in combinations(groups,2):
            for x,y in ((d,0),(-d,0),(0,d),(0,-d)):
                yield [dict(ids=list(g),delta=[x,y]),dict(ids=list(h),delta=[-x,-y])]
                count += 1
                if count >= cap:
                    return


def automatic(w, worker, steps=4, cap=256):
    if steps < 1 or cap < 1 or worker is None:
        raise ValueError("positive search bounds and native verification required")
    rows = differential(w,w.polys,worker)
    if not all(r["agree"] for r in rows):
        return dict(status="blocked",before=rows,error="baseline divergence")
    failed = {r["index"] for r in rows if not r["klayout"]}
    if not failed:
        return dict(status="clean",before=rows,moves=[])
    from .edges import targeted, relocate, landing_edits
    from itertools import chain, islice
    via = list(relocate(w,failed))
    metal = list(landing_edits(w,failed))
    joint = [a+b for a in via for b in metal]
    if len(metal)>1:
        joint.insert(0,[m for group in metal for m in group])
    options = list(islice(chain(joint,via,metal, targeted(w,failed), candidates(w,failed,steps,cap)),cap))
    if getattr(w,"trace",None): w.trace("generate")
    if not options:
        return dict(status="blocked",before=rows,error="no editable objects")
    return dict(select(w,options,worker,baseline=rows),generated=len(options))


def signature(w, polys):
    components = {}
    for i,poly in enumerate(polys):
        components.setdefault(w.original[0][i],[]).append((w.layers[i],str(poly)))
    return sorted((w.original[3].get(net,""),sorted(items)) for net,items in components.items())


def export_verified(source, dest, spec, w, moves, worker):
    """Publish only after fresh GDS decode, component and DRC verification."""
    if worker is None:
        raise ValueError("native check required")
    dest = Path(dest)
    if dest.exists() or dest.suffix.lower() != ".gds":
        raise ValueError("use a new .gds destination")
    after = w.propose(moves,worker)
    if hasattr(w, "_source"):
        if Path(source).read_bytes() != w._source:
            raise ValueError("stale source")
        layout = w._layout.dup()
    else:
        layout = k.Layout()
        layout.read(str(source))
    cell = layout.cell(w.top)
    def hierarchy(ly):
        return {c.name: sorted((ly.cell(inst.cell_index).name,str(inst.cplx_trans),
                                inst.na,inst.nb,str(inst.a),str(inst.b))
                               for inst in c.each_inst()) for c in ly.each_cell()}
    from .isolate import isolate
    if not cell.is_leaf():
        isolate(layout,cell,spec,w,after)
    original_tree = hierarchy(layout)
    pending = []
    index = 0
    for name,pair in spec["layers"].items():
        layer = layout.find_layer(*pair)
        if layer is None:
            continue
        it = cell.begin_shapes_rec(layer)
        while not it.at_end():
            shape = it.shape()
            if not shape.is_text():
                trans = it.trans()
                if shape.polygon.transformed(trans) != w.polys[index]:
                    raise ValueError("stale source")
                if w.polys[index] != after[index]:
                    pending.append((shape.dup(),after[index].transformed(trans.inverted())))
                index += 1
            it.next()
    if index != len(after):
        raise ValueError("source changed")
    for shape,poly in pending:
        shape.polygon = poly
    with TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder)/"verified.gds"
        layout.write(str(tmp))
        decoded = k.Layout()
        decoded.read(str(tmp))
        if hierarchy(decoded) != original_tree:
            raise ValueError("hierarchy changed")
        b = w.box
        fresh = Window(tmp,spec,[b.left,b.bottom,b.right,b.top],w.top,decoded=decoded)
        if signature(fresh,fresh.polys) != signature(w,after):
            raise ValueError("readback component mismatch")
        if not all(r["agree"] and r["klayout"] for r in differential(fresh,fresh.polys,worker)):
            raise ValueError("readback DRC failed")
        os.link(tmp,dest)
        return fresh
