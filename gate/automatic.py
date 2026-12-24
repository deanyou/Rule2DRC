"""Local grid proposals and non-destructive, read-back checked flat exports."""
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
    options = list(candidates(w,failed,steps,cap))
    if not options:
        return dict(status="blocked",before=rows,error="no editable objects")
    return dict(select(w,options,worker),generated=len(options))


def signature(w, polys):
    nets = w.merged(polys)
    components = {}
    for (layer,net),reg in nets.items():
        components.setdefault(net,[]).append((layer,sorted(str(p) for p in reg.each())))
    return sorted((w.original[3].get(net,""),sorted(items)) for net,items in components.items())


def export_verified(source, dest, spec, w, moves, worker):
    """Publish only after fresh GDS decode, component and DRC verification."""
    if worker is None:
        raise ValueError("native check required")
    dest = Path(dest)
    if dest.exists() or dest.suffix.lower() != ".gds":
        raise ValueError("use a new .gds destination")
    after = w.propose(moves)
    layout = k.Layout()
    layout.read(str(source))
    cell = layout.cell(w.top)
    cell.flatten(-1,False)
    for name,pair in spec["layers"].items():
        edits = {}
        for i,layer in enumerate(w.layers):
            if layer == name and w.polys[i] != after[i]:
                key = str(w.polys[i])
                if key in edits:
                    raise ValueError("ambiguous duplicate geometry")
                edits[key] = after[i]
        if not edits:
            continue
        shapes = cell.shapes(layout.find_layer(*pair))
        matches = [(s.dup(),str(s.polygon)) for s in shapes.each()
                   if not s.is_text() and str(s.polygon) in edits]
        if len(matches)!=len(edits) or {key for _,key in matches}!=set(edits):
            raise ValueError("ambiguous flattened mapping")
        for shape,key in matches:
            shape.polygon = edits[key]
    with TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder)/"verified.gds"
        layout.write(str(tmp))
        b = w.box
        fresh = Window(tmp,spec,[b.left,b.bottom,b.right,b.top],w.top)
        if signature(fresh,fresh.polys) != signature(w,after):
            raise ValueError("readback component mismatch")
        if not all(r["agree"] and r["klayout"] for r in differential(fresh,fresh.polys,worker)):
            raise ValueError("readback DRC failed")
        os.link(tmp,dest)
