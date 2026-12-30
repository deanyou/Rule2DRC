"""Finite-grid analog ECOs. Geometry, assignments and legal moves are explicit."""

from itertools import combinations, product
from math import prod


def check(scene, boxes):
    objs = scene["objects"]
    bad = []

    def contact(a, b, margin=0):
        return (
            min(a[2], b[2]) - max(a[0], b[0]) >= margin
            and min(a[3], b[3]) - max(a[1], b[1]) >= margin
        )

    def same(ids):
        return len({objs[i]["net"] for i in ids}) == 1

    def size(a):
        return a[2] - a[0], a[3] - a[1]

    def center(a):
        return a[0] + a[2], a[1] + a[3]

    for i, j in combinations(boxes, 2):
        if objs[i]["layer"] != objs[j]["layer"] or same([i, j]):
            continue
        a, b = boxes[i], boxes[j]
        gap = max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3])
        if gap < scene.get("spacing", 1):
            bad.append(["spacing", i, j])
    for n, r in enumerate(scene["rules"]):
        kind = r["type"]
        ids = r["ids"]
        parts = [boxes[i] for i in ids]
        layers = [objs[i]["layer"] for i in ids]
        if kind == "tap":
            d = r["max_distance"]
            x, y = r["point"]
            ok = any(
                objs[i]["net"] == r["net"]
                and objs[i]["layer"] == r["layer"]
                and a[0] - d <= x <= a[2] + d
                and a[1] - d <= y <= a[3] + d
                for i, a in zip(ids, parts)
            )
        elif kind == "ring":
            l, t, right, b = parts
            x, y, u, v = r["protect"]
            m = r["width"]
            ok = (
                same(ids)
                and objs[ids[0]]["net"] == r["net"]
                and len(set(layers)) == 1
                and l[2] <= x < u <= right[0]
                and b[3] <= y < v <= t[1]
                and min(size(l)[0], size(right)[0], size(t)[1], size(b)[1]) >= m
                and all(contact(a, c, m) for a in (l, right) for c in (t, b))
            )
        elif kind == "pair":
            a, b = parts
            ax, ay = center(a)
            bx, by = center(b)
            ok = (
                layers[0] == layers[1]
                and size(a) == size(b)
                and ax < bx
                and ay == by
                and ax + bx == 4 * r["axis"]
                and b[0] - a[2] >= r["gap"]
            )
        elif kind == "centroid":
            k = r["split"]
            ok = (
                0 < k < len(ids)
                and len(set(map(size, parts))) == 1
                and len(set(layers)) == 1
                and all(
                    sum(center(a)[axis] for a in parts[:k]) * (len(ids) - k)
                    == sum(center(a)[axis] for a in parts[k:]) * k
                    for axis in (0, 1)
                )
                and not any(contact(a, b, 1) for a, b in combinations(parts, 2))
            )
        elif kind == "route":
            ok = (
                len(ids) >= 2
                and same(ids)
                and len(set(layers)) == 1
                and all(contact(a, b, 1) for a, b in zip(parts, parts[1:]))
            )
        elif kind == "stack":
            enc = r["enclosure"]
            ok = (
                len(parts) >= 3
                and len(parts) % 2 == 1
                and same(ids)
                and all(
                    set(scene["vias"][layers[i]]) == {layers[i - 1], layers[i + 1]}
                    and all(
                        h[0] + enc <= parts[i][0]
                        and h[1] + enc <= parts[i][1]
                        and h[2] - enc >= parts[i][2]
                        and h[3] - enc >= parts[i][3]
                        for h in (parts[i - 1], parts[i + 1])
                    )
                    for i in range(1, len(parts), 2)
                )
                and len(set(map(center, parts[1::2]))) == 1
            )
        else:
            raise ValueError("unknown analog rule")
        if kind == "pair" and "branches" in r:
            # Ordered Manhattan runs, with via counts constrained by layer sequence.
            def branch(path):
                seq = [objs[i]["layer"] for i in path]
                lengths = [max(size(boxes[i])) for i in path]
                widths = [min(size(boxes[i])) for i in path]
                return seq, lengths, widths

            path_a, path_b = r["branches"]
            ok = ok and bool(path_a) and branch(path_a) == branch(path_b)
        if not ok:
            bad.append([kind, n])
    return bad


def solve(scene, worker=None):
    import os

    objs = scene["objects"]
    g = scene["grid"]
    if type(g) != int or g <= 0 or not objs or not scene["rules"]:
        raise ValueError("invalid grid or empty scene")
    for r in scene["rules"]:
        if len(set(r["ids"])) != len(r["ids"]) or not r["ids"]:
            raise ValueError("invalid binding")
        if r["type"] == "stack" and any(
            len(set(scene["vias"][objs[i]["layer"]])) != 2 for i in r["ids"][1::2]
        ):
            raise ValueError("invalid via definition")
        if r["type"] == "ring" and r["width"] <= 0:
            raise ValueError("ring width must be positive")
        for key in ("width", "gap", "max_distance", "enclosure"):
            if key in r and (
                type(r[key]) != int or r[key] < 0 or (key == "width" and not r[key])
            ):
                raise ValueError("invalid rule distance")
    if type(scene.get("spacing", 1)) != int or scene.get("spacing", 1) < 0:
        raise ValueError("invalid spacing")
    base = {i: o["box"] for i, o in objs.items()}
    options = []
    for i, o in objs.items():
        x, y, u, v = base[i]
        if x >= u or y >= v or not o["layer"] or not o["net"]:
            raise ValueError("invalid object")
        domain = [[0, 0]] + o.get("moves", [])
        for dx, dy in domain:
            if any(type(z) != int or z % g for z in (x, y, u, v, dx, dy)):
                raise ValueError("off grid")
        options.append(domain)
    count = prod(map(len, options))
    if count > 100000:
        raise ValueError("split search domain before solving")
    before = check(scene, base)
    if binary := worker or os.getenv("ANALOG_SOLVER"):
        return incremental(scene, options, before, count, binary)
    best = None
    for steps in product(*options):
        costs = [abs(x) + abs(y) for x, y in steps]
        score = (sum(costs), sum(bool(c) for c in costs), max(costs))
        if best and score >= best[0]:
            continue
        boxes = {
            i: [x + dx, y + dy, u + dx, v + dy]
            for (i, (x, y, u, v)), (dx, dy) in zip(base.items(), steps)
        }
        if not check(scene, boxes):
            best = score, boxes
    result = dict(before=before, domain=count, status="unsat")
    if best:
        result.update(
            status="repaired" if before else "clean", score=best[0], after=best[1]
        )
    return result


def incremental(scene, options, before, count, binary):
    """Compile independent local tables, never a Cartesian product of unrelated rules."""
    import json, subprocess

    names = list(scene["objects"])
    domains = {}
    lines = []
    for name, opts in zip(names, options):
        x, y, u, v = scene["objects"][name]["box"]
        domains[name] = [[x + a, y + b, u + a, v + b] for a, b in opts]
        lines.append(",".join(str(abs(a) + abs(b)) for a, b in opts))
    lines.append("-")
    factors = []
    for r in scene["rules"]:
        scope = set(r["ids"])
        for branch in r.get("branches", []):
            scope.update(branch)
        factors.append((scope, [r]))
    for a, b in combinations(names, 2):
        x, y = scene["objects"][a], scene["objects"][b]
        if x["layer"] == y["layer"] and x["net"] != y["net"]:
            factors.append(({a, b}, []))
    for scope, rules in factors:
        ids = sorted(names.index(n) for n in scope)
        keys = [names[i] for i in ids]
        sub = dict(scene, rules=rules)
        bits = "".join(
            "0" if check(sub, dict(zip(keys, values))) else "1"
            for values in product(*(domains[n] for n in keys))
        )
        lines.append(",".join(map(str, ids)) + ":" + bits)
    if isinstance(binary, AnalogWorker):
        response = binary.request(lines)
    else:
        response = subprocess.run(
            [binary],
            input="\n".join(lines),
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        ).stdout
    visited, data = response.split(maxsplit=1)
    choices = json.loads(data)
    result = dict(before=before, domain=count, status="unsat", visited=int(visited))
    if choices is not None:
        if len(choices) != len(names) or any(
            type(j) != int or not 0 <= j < len(opts)
            for j, opts in zip(choices, options)
        ):
            raise ValueError("invalid native choice")
        boxes = {n: domains[n][j] for n, j in zip(names, choices)}
        if check(scene, boxes):
            raise ValueError("invalid native repair")
        costs = [sum(map(abs, opts[j])) for j, opts in zip(choices, options)]
        result.update(
            status="repaired" if before else "clean",
            after=boxes,
            score=(sum(costs), sum(c > 0 for c in costs), max(costs)),
        )
    return result


from .native import Worker


class AnalogWorker(Worker):
    """One sequential owner. Each request starts a fresh constraint search."""

    def _request(self, lines):
        self.proc.stdin.write((" ".join(lines) + "\n").encode())
        self.proc.stdin.flush()
        reply = self.proc.stdout.readline(1048576)
        if not reply.endswith(b"\n"):
            raise RuntimeError("incomplete solver frame")
        return reply.decode()

    def request(self, lines):
        if self.closed:
            raise RuntimeError("closed analog solver")
        try:
            return self.pool.submit(self._request, lines).result(self.timeout)
        except BaseException:
            self.close()
            raise
