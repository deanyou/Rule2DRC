import json
import os
from pathlib import Path
import random
import subprocess
import sys
import unittest

from gate import load_yaml
from gate.joint import bindings, audit, solve_joint, finite_moves
from gate.native import compare
from rule_ir import compile_ir
from scripts.joint_bench import fixture, scene, run

ROOT = Path(__file__).resolve().parents[1]
NATIVE = os.getenv("RECT_CHECK")


class JointTests(unittest.TestCase):
    def setUp(self):
        self.ir = compile_ir(load_yaml(ROOT/"examples/sky130_m1_rules.yaml"))
        self.data = json.loads((ROOT/"examples/joint_scene.json").read_text())
        self.args = (self.ir, self.data["layers"], self.data["boxes"], self.data["modes"])
        self.hosts = {(2, 3): 1}

    def test_min_cost_and_locks(self):
        result = solve_joint(*self.args, hosts=self.hosts, limit=55)
        self.assertEqual(result["cost_dbu"], 55)
        self.assertTrue(result["audit"]["accepted"])
        self.assertEqual(result["after"][0], self.data["boxes"][0])
        self.assertEqual(solve_joint(*self.args, hosts=self.hosts, limit=54)["status"], "unsat")
        self.data["modes"][1] = "lock"
        self.assertEqual(solve_joint(*self.args, hosts=self.hosts, limit=55)["status"], "unsat")

    def test_missing_host(self):
        with self.assertRaises(ValueError):
            solve_joint(*self.args)

    def test_expansion_and_translation(self):
        boxes = [[0, 0, 130, 150], [270, 0, 410, 150]]
        r = solve_joint(self.ir, ["met1"]*2, boxes, ["expand", "move"])
        self.assertEqual(r["cost_dbu"], 10)
        self.assertTrue(r["audit"]["accepted"])

    def test_negative_identity(self):
        ir, bounds = fixture()
        for index in range(4):
            boxes, choices, bad = scene(random.Random(index), index)
            result = audit(bounds, boxes, bad, 1)
            self.assertFalse(result["accepted"])
            self.assertEqual(result["introduced"], [(1, 1, 2)])
            self.assertEqual(result["resolved"], [(1, 0, 1)])
            answer = finite_moves(bounds, boxes, choices, 1)
            self.assertEqual(answer["status"], "unsat" if index%2 else "repaired")

    def test_native_fails_closed(self):
        _, bounds = fixture()
        boxes, _, _ = scene(random.Random(1), 0)
        with self.assertRaises(RuntimeError):
            compare("/bin/true", bounds, [boxes])

    @unittest.skipUnless(NATIVE, "set RECT_CHECK")
    def test_native_and_cli(self):
        data = run(12, NATIVE, 42)
        self.assertEqual(data["counts"]["native_predicates"], 324)
        args = [sys.executable, ROOT/"scripts/repair_joint.py", ROOT/"examples/sky130_m1_rules.yaml",
                ROOT/"examples/joint_scene.json", "--native"]
        self.assertEqual(json.loads(subprocess.check_output(args+[NATIVE]))["cost_dbu"], 55)
        blocked = subprocess.run(args+["/bin/true"], capture_output=True)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertFalse(blocked.stdout)

    @unittest.skipUnless(NATIVE, "set RECT_CHECK")
    def test_diagonal_and_edge(self):
        ir = compile_ir({"layers": {"a": [1,0], "b": [2,0]}, "rules": [
            {"type":"separation", "layer":"a", "other_layer":"b", "threshold":0.01}]})
        bound = bindings(ir, ["a","b"], {})
        scenes = [[[0,0,10,10], [x,x,30,30]] for x in (18,20)]
        self.assertEqual(compare(NATIVE, bound, scenes), 2)
        self.assertEqual(audit(bound, *scenes, 1)["resolved"], [(0,0,1)])

    def test_two_simultaneous_failures(self):
        boxes = [[0,0,130,140], [260,0,390,140]]
        fixed = solve_joint(self.ir, ["met1"]*2, boxes, ["both","both"])
        self.assertEqual(fixed["cost_dbu"], 30)
        self.assertEqual(len(fixed["audit"]["resolved"]), 3)
        self.assertEqual(solve_joint(self.ir, ["met1"]*2, fixed["after"],
                                     ["lock","lock"])["status"], "clean")

    @unittest.skipUnless(NATIVE, "set RECT_CHECK")
    def test_random_all_rules(self):
        spec = load_yaml(ROOT/"examples/analog_comprehensive_spec.yaml")
        ir = compile_ir(spec)
        layers = ["met1","met1","via","nsm","nwell","pdiff","poly","met2"]
        bound = bindings(ir, layers, {(4,5):4, (5,2):0})
        rng = random.Random(37)
        scenes = []
        for _ in range(500):
            boxes = []
            for layer in layers:
                x, y = rng.randint(-2000,2000), rng.randint(-2000,2000)
                boxes.append([x, y, x+rng.randint(1,500), y+rng.randint(1,500)])
            scenes.append(boxes)
        self.assertEqual(compare(NATIVE, bound, scenes), 500*len(bound))
