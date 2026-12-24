import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from gate import run_gate
from rule_ir import normalize

ROOT = Path(__file__).resolve().parents[1]


def sample():
    return {"layers": {"m": [1, 0]}, "rules": [
        {"type": kind, "layer": "m", "threshold": 0.1401, "category": "M"}
        for kind in ("width_min", "spacing_self")]}


class GridTests(unittest.TestCase):
    def test_cli_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp)/"spec.yaml", Path(tmp)/"out.drc"
            for change in ({"type": "widht_min"}, {"layer": "x"}, {"threshold": None},
                           {"threshold": True}, {"threshold": float("inf")}, {}):
                spec = sample()
                rule = spec["rules"][0]
                rule.update(change)
                if not change:
                    del rule["threshold"]
                src.write_text(yaml.safe_dump(spec))
                for flags in ([], ["--no-gate"]):
                    out.write_text("stale")
                    p = subprocess.run([sys.executable, ROOT/"scripts/spec2drc.py", src,
                                        "-o", out, *flags], capture_output=True)
                    self.assertEqual(p.returncode, 2, p.stderr)
                    self.assertFalse(out.exists())
                    self.assertFalse(p.stdout)

    def test_grid(self):
        for grid, minimum in [(1, 282), (5, 290)]:
            spec = dict(sample(), grid_nm=grid)
            for delta in (-1, 0, 1):
                scenario = {"pitch_budgets": {"m": (minimum+delta)/1000}}
                self.assertEqual(run_gate(spec, scenario)["passed"], delta >= 0)
        with self.assertRaises(ValueError):
            normalize(dict(sample(), dbu_nm=2, grid_nm=3))

    def test_no_silent_unsupported(self):
        with self.assertRaises(ValueError):
            run_gate(dict(sample(), rules=[{"type": "expression", "expression": "m"}]))
