import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import klayout.db as k
from gate import load_yaml
from gate.analog import solve, check
from gate.eco import preview, bind, calibre, extract

ROOT = Path(__file__).resolve().parents[1]


class Analog(unittest.TestCase):
    def setUp(self):
        self.s = load_yaml(ROOT / "examples/analog_joint.yaml")

    def test_joint(self):
        result = solve(self.s)
        self.assertEqual(result["score"], (11, 5, 3))
        self.assertEqual(
            set(x[0] for x in result["before"]),
            set("tap ring pair centroid route stack".split()),
        )
        self.assertFalse(check(self.s, result["after"]))
        for name in ["tap", "right", "b1", "wire", "cut2"]:
            obj = self.s["objects"][name]
            opts = obj.pop("moves")
            self.assertEqual(solve(self.s)["status"], "unsat")
            obj["moves"] = opts

    def test_branch_match_and_ring(self):
        self.s["rules"][2]["branches"] = [["wire"], ["pad1"]]
        self.assertEqual(solve(self.s)["status"], "unsat")
        self.s["rules"][2].pop("branches")
        self.s["objects"]["right"]["net"] = "OTHER"
        self.assertEqual(solve(self.s)["status"], "unsat")

    def test_lexicographic_ties(self):
        # Repair a four-DBU gap deficit by splitting movement across two objects.
        scene = dict(
            grid=1,
            spacing=5,
            rules=[
                dict(
                    type="tap",
                    ids=["a"],
                    point=[0, 0],
                    max_distance=10,
                    net="A",
                    layer="M1",
                )
            ],
            objects=dict(
                a=dict(
                    layer="M1",
                    net="A",
                    box=[0, 0, 1, 1],
                    moves=[[-1, 0], [-2, 0], [-4, 0]],
                ),
                b=dict(layer="M1", net="B", box=[2, 0, 3, 1], moves=[[3, 0], [2, 0]]),
            ),
        )
        self.assertEqual(solve(scene)["score"], (4, 1, 4))
        scene["objects"]["a"]["moves"].pop()
        self.assertEqual(solve(scene)["score"], (4, 2, 2))

    def test_net_and_grid(self):
        self.s["objects"]["cut1"]["net"] = "OTHER"
        self.assertEqual(solve(self.s)["status"], "unsat")
        self.s["grid"] = 2
        with self.assertRaises(ValueError):
            solve(self.s)

    def test_vcli(self):
        values = "".join(
            "|"
            + o["layer"]
            + ","
            + o["net"]
            + ","
            + ",".join(str(n / 1000) for n in o["box"])
            for o in self.s["objects"].values()
        )
        with patch("gate.eco.subprocess.run") as call:
            call.return_value.stdout = "R2D_BEGIN" + values + "|R2D_END"
            rows = extract()
            bind(self.s, rows)
            self.assertEqual(call.call_args.args[0], ["vcli", "skill", "exec", "-"])
            with self.assertRaises(ValueError):
                bind(self.s, rows + rows[:1])

    def test_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "snapshot.gds"
            ly = k.Layout()
            top = ly.create_cell(self.s["top"])
            for obj in self.s["objects"].values():
                top.shapes(ly.layer(*self.s["layers"][obj["layer"]])).insert(
                    k.Box(*obj["box"])
                )
            ly.write(str(src))
            original = src.read_bytes()
            result = preview(self.s, src)
            self.assertTrue(result["rolled_back"])
            self.assertEqual(len(result["changes"]), 5)
            with patch("gate.eco.calibre", side_effect=RuntimeError("reject")) as run:
                with self.assertRaises(RuntimeError):
                    preview(self.s, src, "deck")
                self.assertFalse(run.call_args.args[0].exists())
            self.assertEqual(original, src.read_bytes())
            top.shapes(ly.layer(4, 0)).insert(k.Box(27, 1, 30, 5))
            ly.write(str(src))
            with self.assertRaisesRegex(ValueError, "snapshot geometry"):
                preview(self.s, src)

    def test_calibre_contract(self):
        path = ROOT / "examples/analog_joint.yaml"
        for count in ["0", "1", "?", "0.1", "0 errors unknown"]:

            def fake(cmd, cwd, **kw):
                self.assertEqual(cmd, ["calibre", "-drc", "run.svrf"])
                (cwd / "summary.txt").write_text(
                    "TOTAL DRC Results Generated: " + count
                )
                (cwd / "drc.rdb").touch()

            with patch("gate.eco.subprocess.run", side_effect=fake):
                if count == "0":
                    self.assertIn("Generated", calibre(path, path, "TEST"))
                else:
                    with self.assertRaises(ValueError):
                        calibre(path, path, "TEST")
