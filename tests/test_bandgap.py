import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from gate.bandgap import audit, compare_spice


class Comparison(unittest.TestCase):
    def test_capacitors(self):
        with TemporaryDirectory() as folder:
            a, b = Path(folder) / "a", Path(folder) / "b"
            a.write_text(".subckt x A B\nC1 A B 250f\nC2 B A 750f\n.ends\n")
            b.write_text(".subckt x A B\nC1 A B 1p\n.ends\n")
            self.assertEqual(compare_spice(a, b)["devices"], 1)
            b.write_text(".subckt x A B\nC1 A B 2p\n.ends\n")
            with self.assertRaises(ValueError):
                compare_spice(a, b)

    @unittest.skipUnless(os.getenv("BGR_ROOT"), "set BGR_ROOT to pinned report")
    def test_real(self):
        root = Path(os.environ["BGR_ROOT"])
        result = audit(root)
        self.assertEqual(result["located"], {"M": 73, "Q": 24, "R": 145})
        self.assertEqual((result["devices"], result["nets"]), (22, 14))
        self.assertEqual(result["unassigned"], {"Q": 12, "R": 12})
        ref = (root / "reference.spice").read_text()
        with TemporaryDirectory() as folder:
            bad = Path(folder) / "bad.spice"
            for old, new in [
                ("109030.60", "109030.63"),
                ("AE=3.6992P", "AE=3P"),
                ("VSS VSS VA", "VSS VDD VA"),
                ("m=2", "m=3"),
            ]:
                bad.write_text(ref.replace(old, new))
                with self.assertRaises(ValueError):
                    compare_spice(root / "bandgap_core_routed.extract.spice", bad)

    @unittest.skipUnless(os.getenv("BGR_ROOT"), "requires Bandgap GDS")
    def test_raw(self):
        from gate.raw_bgr import check
        from collections import Counter
        import klayout.db as k

        root = Path(os.environ["BGR_ROOT"])
        src = root / "bandgap_core_routed.gds"
        ref = root / "reference.spice"
        r = check(src, ref)
        self.assertEqual((r["raw"], r["devices"], r["nets"]), (242, 22, 14))
        self.assertEqual(Counter(t for t, _ in r["isolated"]), {"Q": 12, "R": 12})
        with TemporaryDirectory() as folder:
            path = Path(folder) / "open.gds"
            ly = k.Layout()
            ly.read(str(src))
            ly.clear_layer(ly.layer(68, 44))
            ly.write(str(path))
            with self.assertRaises(ValueError):
                check(path, ref)

    @unittest.skipUnless(os.getenv("BGR_ROOT"), "requires generator manifests")
    def test_markers(self):
        from gate.markers import classify
        from collections import Counter

        rows = classify(os.environ["BGR_ROOT"])
        self.assertEqual(len(rows), 24)
        self.assertEqual(sorted(Counter(r["array"] for r in rows).values()), [4] * 6)
