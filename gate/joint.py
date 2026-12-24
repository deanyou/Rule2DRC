"""Explicit rule bindings on local rectangles. Never infer net or host identity."""
from itertools import product, combinations
import z3
from .repair import check, _valid
from rule_ir import CORE


def bindings(ir, layers, hosts):
    """Bind all width and pair checks. Enclosures require explicit inner->host IDs."""
    if not layers or any(layer not in ir["layers"] for layer in layers):
        raise ValueError("invalid layers")
    result = []
    for r in ir["rules"]:
        kind = r["type"]
        if kind not in CORE:
            raise ValueError("unsupported rule")
        left = [i for i, layer in enumerate(layers) if layer == r["layer"]]
        right = [i for i, layer in enumerate(layers) if layer == r["other_layer"]]
        if kind == "width_min":
            pairs = [(i,) for i in left]
        elif kind == "spacing_self":
            pairs = combinations(left, 2)
        elif kind == "enclosed":
            pairs = []
            for i in left:
                j = hosts.get((r["index"], i))
                if type(j) is not int or j not in right or i == j:
                    raise ValueError("missing or invalid enclosure host")
                pairs.append((i, j))
        else:
            pairs = ((i, j) for i in left for j in right if i != j)
        result.extend((r, ids) for ids in pairs)
    if not result:
        raise ValueError("no applicable rules")
    return result


def validate(boxes, grid):
    if type(grid) is not int or grid <= 0 or not boxes:
        raise ValueError("invalid grid or empty geometry")
    for box in boxes:
        if (len(box) != 4 or any(type(x) is not int or x % grid for x in box)
                or box[0] >= box[2] or box[1] >= box[3]):
            raise ValueError("invalid or off-grid rectangle")


def violations(bounds, boxes):
    return {(rule["index"], *ids) for rule, ids in bounds
            if not check(rule, [boxes[i] for i in ids])}


def audit(bounds, before, after, grid):
    validate(before, grid)
    validate(after, grid)
    if len(before) != len(after):
        raise ValueError("rectangle identity changed")
    old = violations(bounds, before)
    new = violations(bounds, after)
    return {"accepted": not new, "introduced": sorted(new-old),
            "remaining": sorted(old & new), "resolved": sorted(old-new)}


def solve_joint(ir, layers, boxes, modes, *, hosts=None, limit=None):
    """Minimize total movement and outward edge extension over all bound rules."""
    grid = ir["grid_dbu"]
    validate(boxes, grid)
    if len(layers) != len(boxes) or len(modes) != len(boxes):
        raise ValueError("inconsistent geometry")
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError("invalid budget")
    bounds = bindings(ir, layers, hosts or {})
    if not violations(bounds, boxes):
        return {"status": "clean"}
    if limit is not None and all(m in ("lock","move") for m in modes):
        from .incremental import template, reduced
        predicates = tuple((r["type"], r.get("minimum_dbu",0), ids) for r,ids in bounds)
        result = reduced(grid,modes,bounds,boxes,limit)
        if result is None:
            result = template(grid,tuple(modes),predicates).query(boxes,limit)
            result["engine"] = "incremental_z3"
        else:
            result["engine"] = "interval"
        if "after" in result:
            report = audit(bounds, boxes, result["after"], grid)
            if not report["accepted"]:
                return {"status":"blocked", "audit":report}
            result["audit"] = report
        return result
    opt = z3.Optimize()
    opt.set(timeout=5000)
    variables, geometry = [], []
    for i, ((x, y, u, v), mode) in enumerate(zip(boxes, modes)):
        if mode not in ("lock", "move", "expand", "both"):
            raise ValueError("invalid edit mode")
        def step(axis):
            p = z3.Int(f"r{i}_{axis}") * grid
            variables.append(p)
            return p
        dx, dy = (step("x"), step("y")) if mode in ("move", "both") else (0, 0)
        l = b = r = t = 0
        if mode in ("expand", "both"):
            l, b, r, t = [step(a) for a in "lbrt"]
            opt.add(l >= 0, b >= 0, r >= 0, t >= 0)
        geometry.append([x+dx-l, y+dy-b, u+dx+r, v+dy+t])
    for rule, ids in bounds:
        opt.add(_valid(rule, [geometry[i] for i in ids]))
    cost = sum((z3.Abs(p) for p in variables), z3.IntVal(0))
    if limit is not None:
        opt.add(cost <= limit)
    opt.minimize(cost)
    status = opt.check()
    if status != z3.sat:
        return {"status": str(status)}
    model = opt.model()
    after = [[model.eval(z3.IntVal(n) if type(n) is int else n).as_long()
              for n in box] for box in geometry]
    report = audit(bounds, boxes, after, grid)
    if not report["accepted"]:
        return {"status": "blocked", "audit": report}
    return {"status": "repaired", "after": after, "cost_dbu": model.eval(cost).as_long(),
            "audit": report}


def finite_moves(bounds, boxes, choices, grid):
    """Exact small-domain baseline. Each rectangle has an explicit set of translations."""
    validate(boxes, grid)
    if len(choices) != len(boxes) or any(not c for c in choices):
        raise ValueError("missing edit domain")
    best = None
    for action in product(*choices):
        cost = sum(abs(x)+abs(y) for x, y in action)
        after = [[x+a, y+b, u+a, v+b] for (x, y, u, v), (a, b) in zip(boxes, action)]
        validate(after, grid)
        if (best is None or cost < best["cost_dbu"]) and not violations(bounds, after):
            best = dict(status="repaired" if cost else "clean", after=after,
                        cost_dbu=cost, moves=action)
    return best or {"status": "unsat"}
