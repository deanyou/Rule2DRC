import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from gate.device_eco import cluster, read, move, restore, compare


@unittest.skipUnless(os.getenv("OTA_ROOT"), "set OTA_ROOT to the pinned ota5t checkout")
class DeviceECO(unittest.TestCase):
    def setUp(self):
        root = Path(os.environ["OTA_ROOT"])
        self.gds = root / "gds/sky130_leo_ip__ota5t.gds"
        self.sch = root / "xschem/sky130_leo_ip__ota5t.sch"
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / "perturbed.gds"
        self.out = Path(tmp.name) / "out.gds"

    def test_roundtrip(self):
        for master, n in [("nfet", 7), ("nfet$2", 11), ("pfet", 6), ("nfet$3", 6)]:
            for dx, dy in [(50, 0), (-50, 0), (0, 50), (0, -50)]:
                with self.subTest(master=master, dx=dx, dy=dy):
                    ly = read(self.gds)
                    move(cluster(ly, master), dx, dy)
                    ly.write(str(self.src))
                    src = self.src.read_bytes()
                    result = restore(self.gds, self.src, self.sch, self.out)
                    self.assertEqual(result["master"], master)
                    self.assertEqual(result["delta"], [-dx, -dy])
                    self.assertEqual(result["vias"], n)
                    self.assertEqual(result["fingers"], 24)
                    self.assertEqual(len(result["inputs"][0]["a"]), 4)
                    self.assertEqual(self.src.read_bytes(), src)
                    self.out.unlink()

    def test_missing_via(self):
        ly = read(self.gds)
        move(cluster(ly, "nfet")[:-1], 50, 0)
        ly.write(str(self.src))
        with self.assertRaises(ValueError):
            restore(self.gds, self.src, self.sch, self.out, "nfet")
        self.assertFalse(self.out.exists())

    def test_wrong_schematic(self):
        bad = self.src.with_suffix(".sch")
        for key, value in [("W=20", "W=16"), ("lab=Vp", "lab=Vn"), ("L=0.5", "L=0.6")]:
            bad.write_text(self.sch.read_text().replace(key, value, 1))
            with self.assertRaises(ValueError):
                compare(self.gds, bad)

    def test_swapped_input_gates(self):
        ly = read(self.gds)
        for s in ly.top_cell().shapes(ly.layer(70, 5)).each():
            if s.is_text() and s.text.string in ("Vp", "Vn"):
                label = s.text
                label.string = "Vn" if label.string == "Vp" else "Vp"
                s.text = label
        ly.write(str(self.src))
        with self.assertRaisesRegex(ValueError, "LVS mismatch"):
            compare(self.src, self.sch)

    def test_grid_and_existing_output(self):
        ly = read(self.gds)
        move(cluster(ly, "nfet"), 1, 0)
        ly.write(str(self.src))
        with self.assertRaisesRegex(ValueError, "displacement"):
            restore(self.gds, self.src, self.sch, self.out)
        self.out.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            restore(self.gds, self.src, self.sch, self.out)
        self.assertEqual(self.out.read_bytes(), b"existing")

    def test_without_golden(self):
        from gate.align import align
        import klayout.db as k

        for master, anchor in [("nfet", "nfet$2"), ("nfet$2", "nfet")]:
            for dx in [-200, -50, 50, 200]:
                with self.subTest(master=master, dx=dx):
                    ly = read(self.gds)
                    move(cluster(ly, master), dx, 0)
                    ly.write(str(self.src))
                    result = align(self.src, self.sch, self.out, master, anchor)
                    self.assertEqual(result["delta"], [-dx, 0])
                    self.assertTrue(
                        k.LayoutDiff().compare(read(self.gds), read(self.out), 0, 0)
                    )
                    self.out.unlink()

    def test_auto(self):
        from gate.align import auto_align
        import klayout.db as k

        with self.assertRaises(ValueError):
            auto_align(self.gds, self.sch, self.out)
        for name in ("nfet", "nfet$2"):
            for dx in (-200, -50, -5, 5, 50, 200):
                with self.subTest(name=name, dx=dx):
                    ly = read(self.gds)
                    move(cluster(ly, name), dx, 0)
                    ly.write(str(self.src))
                    result = auto_align(self.src, self.sch, self.out)
                    self.assertEqual(result["moving"], name)
                    self.assertEqual(result["delta"], [-dx, 0])
                    self.assertTrue(
                        k.LayoutDiff().compare(read(self.gds), read(self.out), 0, 0)
                    )
                    self.out.unlink()
        ly = read(self.gds)
        for name, dx in zip(("nfet", "nfet$2"), (50, -50)):
            move(cluster(ly, name), dx, 0)
        ly.write(str(self.src))
        with self.assertRaises(ValueError):
            auto_align(self.src, self.sch, self.out)
        self.assertFalse(self.out.exists())

    def test_planar(self):
        from gate.wire_rc import estimate

        golden = estimate(self.gds)
        from gate.planar import repair
        import klayout.db as k

        for d in [5, 50, 100]:
            for x, y in [(d, d), (-d, d), (d, -d), (-d, -d)]:
                ly = read(self.gds)
                move(cluster(ly, "nfet"), x, y)
                move(cluster(ly, "nfet$2"), -x, -y)
                ly.write(str(self.src))
                result = repair(self.src, self.sch, self.out)
                self.assertEqual(estimate(self.out), golden)
                self.assertEqual(result, {"nfet": (-x, -y), "nfet$2": (x, y)})
                self.assertTrue(
                    k.LayoutDiff().compare(read(self.gds), read(self.out), 0, 0)
                )
                self.out.unlink()
