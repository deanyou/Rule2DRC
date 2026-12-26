import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import klayout.db as k
from gate import load_yaml
from gate.analog import solve
from gate.recognize import match, recognize


class Physical(unittest.TestCase):
    def test_match(self):
        def unit(g, x, y):
            return ("nw0", 2, 5, g, [10, 20 + g], x, y)

        a, b = unit(1, 0, 0), unit(2, 8, 0)
        self.assertEqual(len(match([a, b])[0]), 1)
        self.assertFalse(match([a, unit(1, 8, 0)])[0])
        self.assertEqual(len(match([a, b, unit(1, 8, 8), unit(2, 0, 8)])[1]), 1)
        self.assertFalse(match([a, b, unit(1, 8, 8), unit(2, 0, 9)])[1])

    def test_abba_gds(self):
        ly = k.Layout()
        top = ly.create_cell("ABBA")

        def put(l, d, *box):
            return top.shapes(ly.layer(l, d)).insert(k.Box(*box))

        put(67, 20, 0, 0, 330, 8)
        for x in [0, 100, 200, 300]:
            put(65, 20, x, 0, x + 40, 20)
            put(66, 44, x + 2, 2, x + 6, 6)
            put(66, 20, x + 18, -10, x + 22, 50 if x in (0, 300) else 35)
        put(66, 20, 18, 45, 322, 50)
        link = put(66, 20, 118, 30, 222, 35)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "abba.gds"
            ly.write(str(path))
            self.assertEqual(len(recognize(path)["centroids"]), 1)
            link.delete()
            ly.write(str(path))
            self.assertFalse(recognize(path)["centroids"])

    def test_ring(self):
        ly = k.Layout()
        top = ly.create_cell("TEST")

        def put(l, d, *box):
            return top.shapes(ly.layer(l, d)).insert(k.Box(*box))

        for layer in [(64, 20), (93, 44)]:
            put(*layer, 0, 0, 100, 100)
        for b in [
            (0, 0, 10, 100),
            (90, 0, 100, 100),
            (0, 0, 100, 10),
            (0, 90, 100, 100),
        ]:
            put(65, 44, *b)
        put(65, 20, 40, 40, 60, 60)
        put(67, 20, 1, 1, 9, 9)
        cut = put(66, 44, 2, 2, 8, 8)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "guard.gds"
            ly.write(str(path))
            self.assertEqual(recognize(path)["rings"], [0])
            cut.delete()
            ly.write(str(path))
            self.assertFalse(recognize(path)["rings"])

    @unittest.skipUnless(os.getenv("ANALOG_SOLVER"), "build native/analog.rs")
    def test_differential(self):
        scene = load_yaml(
            Path(__file__).resolve().parents[1] / "examples/analog_joint.yaml"
        )
        for gap in range(1, 15):
            scene["spacing"] = gap
            actual = solve(scene)
            actual.pop("visited")
            with patch.dict(os.environ, ANALOG_SOLVER=""):
                self.assertEqual(actual, solve(scene))
