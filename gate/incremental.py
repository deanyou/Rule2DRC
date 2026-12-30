"""Process-local reusable solver for bounded translation-only layouts."""
from functools import lru_cache
from time import monotonic
import z3
from .repair import _valid


class Translation:
    def __init__(self, grid, modes, predicates):
        self.solver = z3.Solver()
        self.inputs = [z3.IntVector(f"b{i}",4) for i in range(len(modes))]
        self.moves = []
        geometry = []
        for i,(mode,box) in enumerate(zip(modes,self.inputs)):
            dx,dy = (z3.Int(f"x{i}")*grid,z3.Int(f"y{i}")*grid) if mode=="move" else (0,0)
            if mode=="move":
                self.moves.append((i,dx,dy))
            geometry.append([p+d for p,d in zip(box,[dx,dy,dx,dy])])
        for kind,d,ids in predicates:
            self.solver.add(_valid(dict(type=kind,minimum_dbu=d),[geometry[i] for i in ids]))
        self.cost = sum((z3.Abs(x)+z3.Abs(y) for _,x,y in self.moves),z3.IntVal(0))

    def query(self, boxes, limit):
        s = self.solver
        deadline = monotonic()+5
        s.push()
        try:
            s.add(*(p==v for row,box in zip(self.inputs,boxes) for p,v in zip(row,box)))
            best = None
            lower, upper = 0, limit
            while lower <= upper:
                remaining = int((deadline-monotonic())*1000)
                if remaining < 1:
                    return {"status":"unknown"}
                s.set(timeout=remaining)
                mid = upper if best is None else (lower+upper)//2
                s.push()
                try:
                    s.add(self.cost <= mid)
                    status = s.check()
                    if status == z3.unknown:
                        return {"status":"unknown"}
                    if status == z3.unsat:
                        lower = mid+1
                    else:
                        model = s.model()
                        cost = model.eval(self.cost).as_long()
                        best = model,cost
                        upper = cost-1
                finally:
                    s.pop()
            if best is None:
                return {"status":"unsat"}
            model,cost = best
            after = [list(b) for b in boxes]
            for i,x,y in self.moves:
                dx,dy = model.eval(x).as_long(),model.eval(y).as_long()
                after[i] = [v+d for v,d in zip(boxes[i],[dx,dy,dx,dy])]
            return dict(status="repaired", after=after, cost_dbu=cost)
        finally:
            s.pop()


@lru_cache(maxsize=8)
def template(grid, modes, predicates):
    return Translation(grid,modes,predicates)


def reduced(grid, modes, bounds, boxes, limit):
    """Prune directions impossible under the total L1 budget, propagate mandatory deltas.

    The sum of distances from zero to the variable intervals is a lower bound.
    Only accept a witness attaining it. Ambiguous cases go to the full model.
    """
    from .repair import check
    edges = []
    ambiguous = []
    for rule, ids in bounds:
        kind = rule["type"]
        if kind == "width_min":
            if not check(rule,[boxes[ids[0]]]):
                return {"status":"unsat"}
            continue
        i,j = ids
        a,b = boxes[i],boxes[j]
        d = rule.get("minimum_dbu",0)
        if kind == "enclosed":
            for axis in (0,1):
                edges.extend([(2*j+axis,2*i+axis,b[axis]+d-a[axis]),
                              (2*i+axis,2*j+axis,a[axis+2]+d-b[axis+2])])
        else:
            opts = [(2*u+k,2*v+k,boxes[u][k+2]+d-boxes[v][k])
                    for u,v in ((i,j),(j,i)) for k in (0,1)]
            if any(c <= -limit for _,_,c in opts):
                continue
            live = [edge for edge in opts if edge[2] <= limit]
            if not live:
                return {"status":"unsat"}
            if len(live)==1:
                edges.extend(live)
            else:
                ambiguous.append(live)
    hi = [0 if mode=="lock" else limit//grid*grid for mode in modes for _ in range(2)]
    lo = [-v for v in hi]
    for _ in range(len(lo)):
        changed = False
        for u,v,c in edges:
            c = -(-c//grid)*grid
            if lo[u]+c > hi[v]:
                return {"status":"unsat"}
            if lo[u]+c > lo[v]:
                lo[v] = lo[u]+c
                changed = True
            if hi[v]-c < hi[u]:
                hi[u] = hi[v]-c
                changed = True
        if not changed:
            # A direction needs at least c units on its two axes. Other
            # coordinates must still pay their own mandatory displacement.
            mins = [max(l,-h,0) for l,h in zip(lo,hi)]
            remaining = limit-sum(mins)
            if remaining < 0:
                return {"status":"unsat"}
            pending = []
            for options in ambiguous:
                live = [(u,v,c) for u,v,c in options
                        if c <= min(hi[v]-lo[u],remaining+mins[u]+mins[v])]
                if not live:
                    return {"status":"unsat"}
                if len(live)==1:
                    edges.extend(live)
                    changed = True
                else:
                    pending.append(live)
            ambiguous = pending
            if not changed:
                break
    delta = [max(l,min(0,h)) for l,h in zip(lo,hi)]
    cost = sum(map(abs,delta))
    if cost > limit:
        return {"status":"unsat"}
    after = [[n+delta[2*i+k%2] for k,n in enumerate(box)] for i,box in enumerate(boxes)]
    if all(check(r,[after[i] for i in ids]) for r,ids in bounds):
        return dict(status="repaired",after=after,cost_dbu=cost)
    return None
