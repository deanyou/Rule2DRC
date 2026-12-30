"""Local channel-placement previews. Never move an isolated channel in silicon."""

from .analog import solve


def project(report, group, grid, radius=1):
    """Use a recognized reference group, retaining all channels as obstacles."""
    if type(grid) != int or grid <= 0 or type(radius) != int or not 0 <= radius <= 12:
        raise ValueError("invalid neighborhood")
    if group not in report["centroids"] + report["pairs"]:
        raise ValueError("unrecognized group")
    ids = group["a"] + group["b"]
    objects = {}
    for i, (_, w, h, gate, _, x, y) in enumerate(report["devices"]):
        objects[str(i)] = dict(
            box=[(x - w) // 2, (y - h) // 2, (x + w) // 2, (y + h) // 2],
            layer="channel",
            net=str(i),
        )
    rule = dict(ids=list(map(str, ids)))
    if len(ids) > 2:
        rule.update(type="centroid", split=len(group["a"]))
    else:
        a, b = sorted(ids, key=lambda i: report["devices"][i][5])
        x, y = report["devices"][a][5:]
        u, v = report["devices"][b][5:]
        if y != v or (x + u) % 4:
            raise ValueError("need a vertical integer mirror axis")
        rule.update(type="pair", ids=[str(a), str(b)], axis=(x + u) // 4, gap=0)
    # A single movable finger per request keeps the search bounded.
    objects[str(ids[0])]["moves"] = [
        [dx * grid, dy * grid]
        for dx in range(-radius, radius + 1)
        for dy in range(-radius, radius + 1)
        if dx or dy
    ]
    return dict(grid=grid, spacing=0, objects=objects, rules=[rule])


def replay(report, group, grid, worker=None):
    scene = project(report, group, grid)
    key = str(group["a"][0])
    golden = scene["objects"][key]["box"]
    x, y, u, v = golden
    scene["objects"][key]["box"] = [x + grid, y, u + grid, v]
    result = solve(scene, worker)
    if result["status"] != "repaired" or result["after"][key] != golden:
        raise ValueError("failed placement round trip")
    return result
