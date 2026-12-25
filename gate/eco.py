"""Read-only VCLI bridge and disposable, non-publishing GDS transactions."""

from pathlib import Path
from collections import Counter
import re
import subprocess
from tempfile import TemporaryDirectory
import klayout.db as k
from .analog import solve

# Only database reads. Capture rectangle layer, net and bounding box in microns.
READ = """let((cv out bb)
 cv=geGetEditCellView()
 out="R2D_BEGIN"
 foreach(s cv~>shapes
   when(s~>objType=="rect" && s~>net
     bb=s~>bBox
     out=strcat(out sprintf(nil "|%s,%s,%.12g,%.12g,%.12g,%.12g"
       s~>layerName s~>net~>name xCoord(car(bb)) yCoord(car(bb))
       xCoord(cadr(bb)) yCoord(cadr(bb))))
   )
 )
 strcat(out "|R2D_END"))"""


def extract(binary="vcli"):
    proc = subprocess.run(
        [binary, "skill", "exec", "-"],
        input=READ,
        text=True,
        capture_output=True,
        timeout=60,
        check=True,
    )
    frames = re.findall(r"R2D_BEGIN(.*?)\|R2D_END", proc.stdout)
    if len(frames) != 1:
        raise ValueError("missing or ambiguous VCLI frame")
    return [row.split(",") for row in frames[0].split("|")[1:]]


def bind(scene, rows):
    from fractions import Fraction

    scale = 1000 / Fraction(str(scene["dbu_nm"]))
    available = []
    for layer, net, *coords in rows:
        values = [Fraction(c) * scale for c in coords]
        if len(values) != 4 or any(x.denominator != 1 for x in values):
            raise ValueError("non-DBU coordinate")
        available.append((layer, net, list(map(int, values))))
    for obj in scene["objects"].values():
        key = obj["layer"], obj["net"], obj["box"]
        if available.count(key) != 1:
            raise ValueError("ambiguous or stale selection")
        available.remove(key)


def calibre(gds, deck, top, binary="calibre"):
    if not re.fullmatch(r"[A-Za-z0-9_.$-]+", top):
        raise ValueError("invalid primary")
    deck = Path(deck).resolve(strict=True)
    if any(c in str(deck) for c in '"\r\n'):
        raise ValueError("invalid deck path")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "candidate.gds").write_bytes(Path(gds).read_bytes())
        (root / "run.svrf").write_text(f"""LAYOUT SYSTEM GDSII
LAYOUT PATH "candidate.gds"
LAYOUT PRIMARY "{top}"
DRC RESULTS DATABASE "drc.rdb" ASCII
DRC SUMMARY REPORT "summary.txt" REPLACE
INCLUDE "{deck}"
""")
        subprocess.run(
            [binary, "-drc", "run.svrf"],
            cwd=root,
            timeout=1800,
            capture_output=True,
            check=True,
        )
        summary = (root / "summary.txt").read_text()
        totals = re.findall(
            r"(?im)^\s*TOTAL DRC Results Generated\s*[:=]\s*(\d+)[ \t]*(?:\([^\n]*\))?[ \t]*$",
            summary,
        )
        if totals != ["0"] or not (root / "drc.rdb").is_file():
            raise ValueError("Calibre failed or incomplete report")
        return summary


def verify_snapshot(layout, scene, boxes):
    """Require complete coverage of geometry on the declared layers."""
    layer_map = scene["layers"]
    if len(set(map(tuple, layer_map.values()))) != len(layer_map):
        raise ValueError("aliased layers")
    expected = Counter(
        (scene["objects"][i]["layer"], tuple(box)) for i, box in boxes.items()
    )
    actual = Counter()
    for name, layer in layer_map.items():
        idx = layout.find_layer(*layer)
        if idx is None:
            continue
        for shape in layout.top_cell().shapes(idx).each():
            if not shape.is_box():
                raise ValueError("unsupported geometry on declared layer")
            b = shape.box
            actual[name, (b.left, b.bottom, b.right, b.top)] += 1
    if actual != expected:
        raise ValueError("snapshot geometry mismatch")


def preview(scene, source, deck=None, live=False):
    if live:
        bind(scene, extract())
    result = solve(scene)
    if result["status"] != "repaired":
        return result
    layout = k.Layout()
    layout.read(str(source))
    top = layout.top_cell()
    if top is None or not top.is_leaf() or top.name != scene["top"]:
        raise ValueError("need matching flat snapshot")
    if abs(layout.dbu * 1000 - scene["dbu_nm"]) > 1e-9:
        raise ValueError("DBU mismatch")
    verify_snapshot(layout, scene, {i: o["box"] for i, o in scene["objects"].items()})
    edits = []
    for name, obj in scene["objects"].items():
        idx = layout.find_layer(*scene["layers"][obj["layer"]])
        if idx is None:
            raise ValueError("missing layer")
        found = [
            s.dup()
            for s in top.shapes(idx).each()
            if s.is_box() and s.box == k.Box(*obj["box"])
        ]
        if len(found) != 1:
            raise ValueError("ambiguous snapshot")
        if obj["box"] != result["after"][name]:
            edits.append((found[0], name))
    with TemporaryDirectory() as folder:
        dst = Path(folder) / "preview.gds"
        for shape, name in edits:
            shape.box = k.Box(*result["after"][name])
        layout.write(str(dst))
        check = k.Layout()
        check.read(str(dst))
        verify_snapshot(check, scene, result["after"])
        result["calibre"] = calibre(dst, deck, top.name) if deck else None
        result["changes"] = [
            dict(id=i, before=scene["objects"][i]["box"], after=result["after"][i])
            for _, i in edits
        ]
    result["rolled_back"] = True
    return result
