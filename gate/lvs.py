"""Restricted SKY130 HD inverter check. No general device recognition."""
from collections import Counter
import klayout.db as k


def compare_inv(window, path, spice):
    ly=k.Layout()
    ly.read(str(path))
    top=ly.top_cell()
    def drawing(layer,dt=20):
        return k.Region(top.begin_shapes_rec(ly.layer(layer,dt))).merged()
    diff,poly,well,contacts=drawing(65),drawing(66),drawing(64),drawing(66,44)
    def name(part):
        cuts=contacts.interacting(part)
        nets={window.original[0][i] for i,p in enumerate(window.polys)
              if window.layers[i]=="li" and not (k.Region(p)&cuts).is_empty()}
        if len(nets)!=1:
            raise ValueError("open or short at local contact")
        return window.original[3][nets.pop()]
    bulk={}
    for dt in (5,59):
        for s in top.shapes(ly.layer(64,dt)).each():
            if s.is_text():
                bulk.setdefault(dt,set()).add(s.text.string)
    found=Counter()
    for active in diff.each():
        a=k.Region(active)
        gate=a & poly
        sd=a-poly
        if gate.size()!=1 or sd.size()!=2:
            raise ValueError("only isolated single-gate devices supported")
        pmos=not (a&well).is_empty()
        body=bulk[5 if pmos else 59]
        if len(body)!=1:
            raise ValueError("ambiguous body")
        ends=tuple(sorted(name(k.Region(p)) for p in sd.each()))
        g=gate.bbox()
        found[pmos,name(poly.interacting(gate)),ends,next(iter(body)),g.height(),g.width()]+=1
    expected=Counter()
    for line in spice.read_text().splitlines():
        if line.startswith("X"):
            _,d,g,s,b,model,w,l=line.split()
            nm=lambda x: round(float(x.split("=")[1].rstrip("u"))/1000)
            expected["pfet" in model,g,tuple(sorted([d,s])),b,nm(w),nm(l)]+=1
    return sum(found.values())==2 and found==expected


def extract_hd(window,path):
    """Flat SKY130 HD, dimensions in nm, fixed bulk labels as in compare_inv."""
    ly=k.Layout()
    ly.read(str(path))
    top=ly.top_cell()
    def reg(layer,dt=20):
        return k.Region(top.begin_shapes_rec(ly.layer(layer,dt))).merged()
    active,poly,well,contacts=reg(65),reg(66),reg(64),reg(66,44)
    li=[(window.original[0][i],k.Region(p)) for i,p in enumerate(window.polys)
        if window.layers[i]=="li"]
    def net(p):
        cuts=contacts.interacting(k.Region(p))
        ids={n for n,r in li if not (r & cuts).is_empty()}
        if len(ids)>1:
            raise ValueError("multiple LI segments")
        if not ids:
            return str(p)
        i=ids.pop()
        return window.original[3].get(i,"#"+str(i))
    result=[]
    for gate in (active & poly).each():
        g=gate.bbox()
        terminal=[net(p) for p in (active-poly).interacting(k.Region(gate)).each()]
        if len(terminal)!=2 or not gate.is_box():
            raise ValueError("unsupported channel")
        is_p=not (k.Region(gate)&well).is_empty()
        result.append((is_p,g.height(),g.width(),net(next(poly.interacting(k.Region(gate)).each())),
                       "VPB" if is_p else "VNB",*terminal))
    return result


def compare_hd(window,path,spice):
    import networkx as nx
    expected=[]
    for line in spice.read_text().splitlines():
        if line.startswith(".subckt "):
            pins=set(line.split()[2:])
        if line.startswith("X"):
            _,d,g,s,b,model,w,l=line.split()
            nm=lambda x:round(float(x.split("=")[1].rstrip("u"))/1000)
            expected.append(("pfet" in model,nm(w),nm(l),g,b,d,s))
    def graph(devices):
        graph=nx.MultiGraph()
        for i,(p,w,l,*nets) in enumerate(devices):
            graph.add_node(i,kind=(p,w,l))
            for role,n in zip(("G","B","SD","SD"),nets):
                graph.add_node(n,kind=n if n in pins else "internal")
                graph.add_edge(i,n,role=role)
        return graph
    return bool(expected) and nx.is_isomorphic(graph(expected),graph(extract_hd(window,path)),
        node_match=lambda a,b:a==b,edge_match=nx.algorithms.isomorphism.categorical_multiedge_match("role",None))
