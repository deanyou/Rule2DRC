"""Full-context pass/fail differential for the five Rule IR predicates."""
import klayout.db as k
from .window import region, rects


def scan(boxes, d, gap):
    """Positive-width scan slabs. Adjacent intervals represent continuous metal."""
    for axis in (0, 1):
        spans = [(b.left,b.right,b.bottom,b.top) if axis else
                 (b.bottom,b.top,b.left,b.right) for b in boxes]
        for p in sorted({a for a,b,c,e in spans} | {b for a,b,c,e in spans}):
            merged = []
            for lo,hi in sorted((c,e) for a,b,c,e in spans if a <= p < b):
                if merged and lo <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], hi)
                else:
                    merged.append([lo,hi])
            if gap:
                if any(c-b < d for (_,b),(c,_) in zip(merged, merged[1:])):
                    return False
            elif any(b-a < d for a,b in merged):
                return False
    return True


def clear(a, b, d):
    return max(a.left-b.right, b.left-a.right, a.bottom-b.top, b.bottom-a.top) >= d


def covered(box, outer):
    # Disjoint trapezoids from merged Manhattan polygons.
    return sum(max(0, min(box.right,b.right)-max(box.left,b.left)) *
               max(0, min(box.top,b.top)-max(box.bottom,b.bottom)) for b in outer) == box.area()


def indexed(groups, d, worker):
    events = sorted(((i,b) for i,g in enumerate(groups) for b in g),
                                           key=lambda x:x[1].left)
    active = []
    ok = True
    for i,b in events:
        active = [(j,a) for j,a in active if a.right+d > b.left]
        if any(i != j and not clear(a,b,d) for j,a in active):
            ok = False
            break
        active.append((i,b))
    if worker:
        coords = " ".join(f"{i} {b.left} {b.bottom} {b.right} {b.top}" for i,b in events)
        worker.verify([f"sweep {d} {coords}"],["1" if ok else "0"])
    return ok


def differential(window, polys, worker=None, *, baseline=None, dirty=None):
    if baseline is not None:
        if dirty is None:
            raise ValueError("dirty layers required")
        relevant = [r for r in window.ir["rules"]
                    if r["layer"] in dirty or r["other_layer"] in dirty]
    else:
        relevant = window.ir["rules"]
    used = {v for r in relevant for v in (r["layer"],r["other_layer"]) if v}
    by_layer = {layer: region([p for i,p in enumerate(polys) if window.layers[i] == layer])
                for layer in used}
    parts = {layer: [rects(p) for p in reg.each()] for layer,reg in by_layer.items()}
    rows = list(baseline) if baseline is not None else [None]*len(relevant)
    for rule in relevant:
        layer, other = rule["layer"], rule["other_layer"]
        kind = rule["type"]
        d = rule.get("minimum_dbu", 0)
        a = by_layer[layer]
        left = [box for part in parts[layer] for box in part]
        if kind == "width_min":
            reference = a.width_check(d, False, k.Region.Square).is_empty()
            predicted = scan(left,d,False)
        elif kind == "spacing_self":
            reference = a.space_check(d, False, k.Region.Square).is_empty()
            predicted = indexed(parts[layer],d,worker) and scan(left,d,True)
        else:
            b = by_layer[other]
            right = [box for part in parts[other] for box in part]
            if kind == "enclosed":
                reference = (a-b).is_empty() and a.enclosed_check(b,d,False,k.Region.Square).is_empty()
                predicted = all(covered(x.enlarged(d,d), right) for x in left)
            else:
                reference = (a & b).is_empty()
                if kind == "separation":
                    reference = reference and a.separation_check(b,d,False,k.Region.Square).is_empty()
                elif kind != "no_overlap":
                    raise ValueError("unhandled predicate")
                predicted = indexed([left,right],d,worker)
        rows[rule["index"]] = dict(index=rule["index"], type=kind, klayout=reference,
                         scan=predicted, agree=reference == predicted,
                         applicable=bool(left) and (not other or bool(parts[other])))
    return rows


def select(window, candidates, worker=None):
    """Rank complete candidate move sets by total DBU translation and recheck full context."""
    before = differential(window, window.polys, worker)
    result = {"before": before, "rejected": [], "status": "blocked"}
    if not all(row["agree"] for row in before):
        result["error"] = "baseline divergence"
        return result
    if not candidates:
        result["status"] = "inspection"
        return result
    best = None
    for index, moves in enumerate(candidates):
        try:
            after = window.propose(moves)
        except ValueError as exc:
            result["rejected"].append(dict(index=index, reason=str(exc)))
            continue
        dirty = {window.layers[i] for move in moves for i in move["ids"]}
        rows = differential(window, after, worker, baseline=before, dirty=dirty)
        if rows != differential(window, after):
            raise RuntimeError("incremental and full reports disagree")
        if not all(row["agree"] and row["klayout"] for row in rows):
            result["rejected"].append(dict(index=index, reason="DRC or divergence", checks=rows))
            continue
        cost = sum(len(move["ids"])*sum(map(abs,move["delta"])) for move in moves)
        if best is None or cost < best:
            best = cost
            result.update(status="accepted", index=index, moves=moves, cost_dbu=cost, after=rows)
    return result
