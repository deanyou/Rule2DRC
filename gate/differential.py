"""Full-context pass/fail differential for the five Rule IR predicates."""
from itertools import combinations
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


def native_pairs(worker, rule, pairs):
    """Compare exact rectangle pairs of the polygon decomposition, in bounded frames."""
    rows, expected = [], []
    d = rule.get("minimum_dbu", 0)
    for a,b in pairs:
        rows.append(f"{rule['type']} {d} {a.left} {a.bottom} {a.right} {a.top} "
                    f"{b.left} {b.bottom} {b.right} {b.top}")
        expected.append("1" if clear(a,b,d) else "0")
        if len(rows) == 4096:
            worker.verify(rows, expected)
            rows, expected = [], []
    if rows:
        worker.verify(rows, expected)


def differential(window, polys, worker=None):
    by_layer = {layer: region([p for i,p in enumerate(polys) if window.layers[i] == layer])
                for layer in window.ir["layers"]}
    parts = {layer: [rects(p) for p in reg.each()] for layer,reg in by_layer.items()}
    rows = []
    for rule in window.ir["rules"]:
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
            predicted = scan(left,d,True) and all(clear(x,y,d)
                for p,q in combinations(parts[layer],2) for x in p for y in q)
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
                predicted = all(clear(x,y,d) for x in left for y in right)
        if worker and kind in ("spacing_self","no_overlap","separation"):
            if kind == "spacing_self":
                pairs = ((x,y) for p,q in combinations(parts[layer],2) for x in p for y in q)
            else:
                pairs = ((x,y) for x in left for y in right)
            native_pairs(worker, rule, pairs)
        rows.append(dict(index=rule["index"], type=kind, klayout=reference,
                         scan=predicted, agree=reference == predicted,
                         applicable=bool(left) and (not other or bool(parts[other]))))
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
        rows = differential(window, after, worker)
        if not all(row["agree"] and row["klayout"] for row in rows):
            result["rejected"].append(dict(index=index, reason="DRC or divergence", checks=rows))
            continue
        cost = sum(len(move["ids"])*sum(map(abs,move["delta"])) for move in moves)
        if best is None or cost < best:
            best = cost
            result.update(status="accepted", index=index, moves=moves, cost_dbu=cost, after=rows)
    return result
