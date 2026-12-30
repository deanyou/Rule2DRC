"""Independent optional cross-check for parallel-edge boundary fixtures."""
import unittest
from pathlib import Path

from gate import load_yaml
from gate.repair import samples
from rule_ir import compile_ir

try:
    import klayout.db as db
except ImportError:
    db = None


def clean(rule, boxes):
    regions = [db.Region(db.Box(*box)) for box in boxes]
    first = regions[0]
    d = rule.get("minimum_dbu")
    if rule["type"] == "width_min":
        return first.width_check(d).is_empty()
    second = regions[1]
    if rule["type"] == "enclosed":
        return (first - second).is_empty() and first.enclosed_check(second, d).is_empty()
    if rule["type"] == "spacing_self":
        return (first + second).space_check(d).is_empty()
    if rule["type"] == "separation":
        return first.separation_check(second, d).is_empty()
    return (first & second).is_empty()


@unittest.skipIf(db is None, "install klayout-pya extra for geometry cross-check")
class GeometryTests(unittest.TestCase):
    def test_boundary_pairs(self):
        examples = Path(__file__).resolve().parents[1]/"examples"
        for name in ("analog_comprehensive_spec", "sky130_m1_rules"):
            ir = compile_ir(load_yaml(examples / (name+".yaml")))
            for row in samples(ir, 10):
                for key in ("clean", "before", "after"):
                    self.assertEqual(clean(row["rule"], row[key]), key != "before", row)
