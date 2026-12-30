import unittest
from pathlib import Path

from gate import load_yaml
from gate.repair import check, samples, solve
from rule_ir import compile_ir, CORE

EXAMPLE = Path(__file__).resolve().parents[1]/"examples/analog_comprehensive_spec.yaml"


class RepairTests(unittest.TestCase):
    def test_replay_and_lower_bound(self):
        ir = compile_ir(load_yaml(EXAMPLE))
        rows = list(samples(ir, 3))
        self.assertEqual(len(rows), 24)
        self.assertEqual({row["rule"]["type"] for row in rows}, set(CORE))
        for row in rows:
            rule, before = row["rule"], row["before"]
            self.assertFalse(check(rule, before))
            self.assertTrue(check(rule, row["after"]))
            self.assertEqual(solve(rule, row["after"], 1)["status"], "clean")
            for constraints in ({"locked": True}, {"limit": row["cost_dbu"]-1}):
                self.assertEqual(solve(rule, before, 1, **constraints)["status"], "unsat")
            act = row["action"]
            delta = act["delta_dbu"]
            if act["type"] == "expand":
                l, b, r, t = delta
                delta = [-l, -b, r, t]
            else:
                delta = delta * 2
            boxes = [box.copy() for box in before]
            i = act["target"]
            boxes[i] = [a+b for a, b in zip(boxes[i], delta)]
            self.assertEqual(boxes, row["after"])

    def test_multiple_edges(self):
        rule = {"type": "enclosed", "minimum_dbu": 10}
        result = solve(rule, [[0, 0, 20, 20], [-5, 0, 25, 20]], 5)
        self.assertEqual(result["cost_dbu"], 30)
        self.assertEqual(result["after"][1], [-10, -10, 30, 30])

    def test_off_grid_and_nonpositive(self):
        for box in ([0, 0, 3, 5], [0, 0, 0, 5]):
            with self.assertRaises(ValueError):
                solve({"type": "width_min", "minimum_dbu": 10}, [box], 5)
