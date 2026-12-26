"""Isolated rectangular test cases in DBU. A is anchored except for width."""
import z3

from rule_ir import CORE


def check(rule, boxes):
    """Independent integer predicate. Spacing uses the L-infinity metric."""
    x, y, u, v = boxes[0]
    d = rule.get("minimum_dbu", 0)
    kind = rule["type"]
    if kind == "width_min":
        return min(u-x, v-y) >= d
    a, b, c, e = boxes[1]
    if kind == "enclosed":
        return min(x-a, y-b, c-u, e-v) >= d
    if kind in ("spacing_self", "separation", "no_overlap"):
        return max(a-u, x-c, b-v, y-e) >= d
    raise ValueError("unknown rule")


def _valid(rule, boxes):
    x, y, u, v = boxes[0]
    d = rule.get("minimum_dbu", 0)
    if rule["type"] == "width_min":
        return z3.And(u-x >= d, v-y >= d)
    a, b, c, e = boxes[1]
    if rule["type"] == "enclosed":
        return z3.And(a+d <= x, b+d <= y, u+d <= c, v+d <= e)
    return z3.Or(u+d <= a, v+d <= b, c+d <= x, e+d <= y)


def solve(rule, boxes, grid, *, locked=False, limit=None):
    """Minimize L1 edit distance on a grid, with deterministic tie breaks."""
    kind = rule["type"]
    if kind not in CORE or type(grid) is not int or grid <= 0:
        raise ValueError("invalid type or grid")
    d = rule.get("minimum_dbu")
    if kind != "no_overlap" and (type(d) is not int or d <= 0 or d % grid):
        raise ValueError("invalid minimum")
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("invalid edit limit")
    if len(boxes) != (1 if kind == "width_min" else 2):
        raise ValueError("wrong rectangle count")
    for box in boxes:
        if (len(box) != 4 or any(type(n) is not int or n % grid for n in box)
                or box[0] >= box[2] or box[1] >= box[3]):
            raise ValueError("invalid rectangle or off-grid coordinate")
    if check(rule, boxes):
        return {"status": "clean"}
    opt = z3.Optimize()
    opt.set(timeout=5000)
    target = len(boxes)-1
    a, b, c, e = boxes[target]
    translate = kind in ("separation", "no_overlap", "spacing_self")
    params = [z3.Int(f"step{i}") * grid for i in range(2 if translate else 4)]
    if translate:
        dx, dy = params
        changed = [a+dx, b+dy, c+dx, e+dy]
    else:
        left, bottom, right, top = params
        opt.add(*(p >= 0 for p in params))
        changed = [a-left, b-bottom, c+right, e+top]
    cost = sum(z3.Abs(p) for p in params)
    if locked:
        opt.add(cost == 0)
    if limit is not None:
        opt.add(cost <= limit)
    opt.add(_valid(rule, list(boxes[:target])+[changed]))
    opt.minimize(cost)
    for p in params:
        opt.minimize(p)
    status = opt.check()
    if status != z3.sat:
        return {"status": str(status)}
    model = opt.model()
    after = [list(box) for box in boxes]
    after[target] = [model.eval(n).as_long() for n in changed]
    if not check(rule, after):
        raise RuntimeError("solver and geometry predicate disagree")
    return {"status": "repaired", "after": after, "cost_dbu": model.eval(cost).as_long(),
            "action": {"type": "move" if translate else "expand", "target": target,
                       "delta_dbu": [model.eval(p).as_long() for p in params]}}


def samples(ir, count):
    """Perturb boundary-clean fixtures. Reject unrepresentable width/gap examples."""
    g = ir["grid_dbu"]
    for rule in ir["rules"]:
        kind = rule["type"]
        d = rule.get("minimum_dbu", 0)
        if kind in ("width_min", "spacing_self", "separation") and d <= g:
            raise ValueError(f"rule {rule['index']} has no positive subminimum width/gap")
        for i in range(count):
            size = d + (i+2)*g
            steps = max(1, d//g - 1)
            delta = (1 + i % steps)*g
            if kind == "width_min":
                clean = [[0, 0, d, size]]
            elif kind == "enclosed":
                clean = [[0, 0, size, size], [-d, -d, size+d, size+d]]
            else:
                clean = [[0, 0, size, size], [size+d, 0, 2*size+d, size]]
            before = [box.copy() for box in clean]
            if kind == "width_min":
                before[0][2] -= delta
            elif kind == "enclosed":
                before[1][2] -= delta
            else:
                before[1][0] -= delta
                before[1][2] -= delta
            result = solve(rule, before, g)
            if not check(rule, clean) or result["status"] != "repaired" or result["cost_dbu"] != delta:
                raise RuntimeError("boundary fixture disagrees with optimizer")
            yield {"schema": "isolated-rect.v1", "rule": rule, "grid_dbu": g,
                   "dbu_nm": ir["dbu_nm"], "clean": clean, "before": before, **result}
