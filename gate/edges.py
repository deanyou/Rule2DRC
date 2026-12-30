"""Grid-aligned edits of complete opposing Manhattan segments."""
import klayout.db as k


def edit(poly, index, dx, dy):
    pts = list(poly.each_point_hull())
    if poly.holes() or type(index) is not int or not 0 <= index < len(pts):
        raise ValueError("expected simple hull edge")
    a,b = pts[index],pts[(index+1)%len(pts)]
    if (a.x==b.x and dy) or (a.y==b.y and dx):
        raise ValueError("non-normal edge move")
    for j in (index,(index+1)%len(pts)):
        pts[j] = pts[j]+k.Vector(dx,dy)
    result = k.Polygon(pts)
    edges = list(result.each_edge())
    for i,e in enumerate(edges):
        for j in range(i+2,len(edges)):
            if not (i==0 and j==len(edges)-1) and e.bbox().touches(edges[j].bbox()):
                raise ValueError("self intersection")
    merged = k.Region(result).merged()
    if (result.num_points()!=len(pts) or not result.is_rectilinear()
            or merged.size()!=1 or merged.area()!=result.area()
            or result.area()<=0):
        raise ValueError("invalid edited polygon")
    return result


def targeted(w,failed):
    for r in w.ir["rules"]:
        if r["index"] not in failed or r["type"]!="spacing_self":
            continue
        ids = [i for i in w.local if w.layers[i]==r["layer"]]
        grid = w.ir["grid_dbu"]
        d = r["minimum_dbu"]
        for n,i in enumerate(ids):
            for j in ids[n+1:]:
                for u,a in enumerate(w.polys[i].each_edge()):
                    for v,b in enumerate(w.polys[j].each_edge()):
                        if a.dx()*b.dx()+a.dy()*b.dy() >= 0:
                            continue
                        vertical = a.dx()==0
                        gap = (b.p1.x-a.p1.x) if vertical else (b.p1.y-a.p1.y)
                        if not 0 < abs(gap) < d or not a.bbox().enlarged(d-1,d-1).touches(b.bbox()):
                            continue
                        steps = (d-abs(gap)+grid-1)//grid
                        sign = 1 if gap>0 else -1
                        for left in sorted(range(steps+1),key=lambda x:abs(steps-2*x)):
                            moves = []
                            for obj,edge,t in ((i,u,-left),(j,v,steps-left)):
                                if t:
                                    shift = sign*t*grid
                                    moves.append(dict(ids=[obj],edge=edge,
                                                      delta=[shift,0] if vertical else [0,shift]))
                            yield moves


def relocate(w,failed):
    """Project a cut or array onto the feasible interval of a rectangular landing."""
    for r in w.ir["rules"]:
        layer = r["layer"]
        if (r["index"] not in failed or r["type"]!="enclosed" or
                r["other_layer"] not in w.vias.get(layer,())):
            continue
        arrays = {i:a["ids"] for a in w.arrays() for i in a["ids"]}
        grid,d = w.ir["grid_dbu"],r["minimum_dbu"]
        for i in w.local:
            if w.layers[i]!=layer:
                continue
            ids = arrays.get(i,[i])
            if i!=ids[0]:
                continue
            cut = k.Box()
            for j in ids:
                cut += w.polys[j].bbox()
            for host in w.original[1][i,r["other_layer"]]:
                p = w.polys[host]
                if not p.is_box():
                    continue
                b = p.bbox()
                delta = []
                for lo,hi in [(b.left+d-cut.left,b.right-d-cut.right),
                              (b.bottom+d-cut.bottom,b.top-d-cut.top)]:
                    low,high = -(-lo//grid),hi//grid
                    if low>high:
                        break
                    delta.append(grid*max(low,min(0,high)))
                if len(delta)==2 and any(delta):
                    yield [dict(ids=ids,delta=delta)]


def landing_edits(w, failed):
    """Extend rectangular landings by the largest deficit per edge."""
    for r in w.ir["rules"]:
        layer, side = r["layer"], r["other_layer"]
        if (r["index"] not in failed or r["type"]!="enclosed" or
                side not in w.vias.get(layer,())):
            continue
        grid,d=w.ir["grid_dbu"],r["minimum_dbu"]
        needs={}
        for i in w.local:
            if w.layers[i]!=layer:
                continue
            cut=w.polys[i].bbox().enlarged(d,d)
            for j in w.original[1][i,side]:
                if j not in w.local or not w.polys[j].is_box():
                    continue
                b=w.polys[j].bbox()
                for edge,gap in enumerate((b.left-cut.left,cut.top-b.top,cut.right-b.right,b.bottom-cut.bottom)):
                    if gap>0:
                        needs[j,edge]=max(needs.get((j,edge),0),((gap+grid-1)//grid)*grid)
        for (j,edge),v in sorted(needs.items()):
            yield [dict(ids=[j],edge=edge,delta=[[-v,0],[0,v],[v,0],[0,-v]][edge])]
