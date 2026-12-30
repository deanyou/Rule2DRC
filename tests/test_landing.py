import os, unittest
from gate.native import Worker


@unittest.skipUnless(os.getenv("RECT_CHECK"), "native worker required")
class Landing(unittest.TestCase):
    def test_edge_and_landing_swap(self):
        with Worker(os.environ["RECT_CHECK"]) as worker:
            cut = "landing 0 0 2 2 2 0 4 2 "
            self.assertTrue(worker.landings([cut + "0 0 2 2 2 0 4 2"]))
            self.assertFalse(worker.landings([cut + "0 0 2 2 0 0 2 2 2 0 4 2 2 0 4 2"]))
            self.assertTrue(worker.landings([cut + "-3 0 0 2 -3 0 0 2"]))

    def test_box(self):
        import klayout.db as k
        from gate.edges import edit

        p = k.Polygon(k.Box(0, 0, 10, 10))
        with Worker(os.environ["RECT_CHECK"]) as w:
            for i in range(4):
                dx, dy = (2, 0) if i % 2 == 0 else (0, 2)
                self.assertEqual(w.edit_box(p, i, dx, dy), edit(p, i, dx, dy))
            with self.assertRaises(ValueError):
                w.edit_box(p, 0, 10, 0)
            self.assertEqual(w.edit_box(p, 1, 0, 5), edit(p, 1, 0, 5))

    def test_enclosure_union(self):
        with Worker(os.environ["RECT_CHECK"]) as w:
            self.assertTrue(w.landings(["covers 1 0 0 10 10 0 0 4 10 4 0 10 10"]))
            self.assertFalse(w.landings(["covers 1 0 0 10 10 0 0 4 10 5 0 10 10"]))
