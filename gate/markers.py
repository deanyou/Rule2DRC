"""Compare disconnected device sites with generator port coordinates."""

import json
from pathlib import Path
import klayout.db as k
from .raw_bgr import extract


def classify(root):
    root = Path(root)
    path = root / "bandgap_core_routed.gds"
    isolated = []
    extract(path, isolated)
    ly = k.Layout()
    ly.read(str(path))
    result = []
    for typ, layer, prefix in [("Q", (82, 44), "pnp_"), ("R", (66, 13), "res_")]:
        it = ly.top_cell().begin_shapes_rec(ly.layer(*layer))
        while not it.at_end():
            (name,) = [
                p.inst().cell.name.split("__")[0]
                for p in it.path()
                if p.inst().cell.name.startswith(prefix) and "__" in p.inst().cell.name
            ]
            if name not in {
                "pnp_su",
                "pnp_ctat",
                "pnp_ptat",
                "res_trim",
                "res_r1",
                "res_r2",
            }:
                raise ValueError("unknown array")
            ports = json.loads((root / (name + ".gen.json")).read_text())["ports"]
            pts = {
                p["name"]: k.Point(round(1000 * p["x_um"]), round(1000 * p["y_um"]))
                for p in ports
            }
            centers = (
                [v for key, v in pts.items() if key.endswith("_E")]
                if typ == "Q"
                else [
                    k.Box(v, pts[key[:-1] + "B"]).center()
                    for key, v in pts.items()
                    if key.endswith("_A")
                ]
            )
            center = it.shape().bbox().center()
            point = it.trans() * center
            hit = any(
                t == typ and k.Box.from_s(box).contains(point) for t, box in isolated
            )
            if hit == (center in centers):
                raise ValueError("port and connectivity conflict")
            if hit:
                side = (
                    "left"
                    if center.x < min(p.x for p in centers)
                    else "right" if center.x > max(p.x for p in centers) else "internal"
                )
                result.append(dict(array=name, side=side, center=[point.x, point.y]))
            it.next()
    if len(result) != len(isolated):
        raise ValueError("incomplete mapping")
    return result


if __name__ == "__main__":
    import sys

    print(json.dumps(classify(sys.argv[1]), indent=2))
