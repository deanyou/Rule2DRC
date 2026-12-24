"""Strict batch comparison with the floorplan-core bridge."""
import subprocess

from .joint import violations


def compare(binary, bounds, scenes):
    rows = []
    expected = []
    for boxes in scenes:
        failed = violations(bounds, boxes)
        for rule, ids in bounds:
            coords = [n for i in ids for n in boxes[i]]
            rows.append(" ".join(map(str, [rule["type"], rule.get("minimum_dbu", 0), *coords])))
            expected.append("0" if (rule["index"], *ids) in failed else "1")
    if not rows:
        raise ValueError("empty comparison")
    proc = subprocess.run([binary], input="\n".join(rows)+"\n", capture_output=True,
                          check=True, text=True, timeout=30)
    if proc.stdout.splitlines() != expected:
        raise RuntimeError("floorplan-core disagreement or incomplete response")
    return len(rows)
