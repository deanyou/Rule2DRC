import os
import tempfile
import unittest
from pathlib import Path

from gate.native import Worker, compare
from scripts.joint_bench import fixture, scene
import random

try:
    import klayout.db as k
    from gate.window import Window
    from gate.differential import select, differential
except ModuleNotFoundError as e:
    if e.name != "klayout":
        raise
    k = None


@unittest.skipUnless(k, "install klayout-pya")
class WindowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"sample.gds"
        layout = k.Layout()
        layout.dbu = .001
        cell = layout.create_cell("top")
        tile = layout.create_cell("cut")
        tile.shapes(layout.layer(3,0)).insert(k.Box(0,0,10,10))
        cell.insert(k.CellInstArray(tile.cell_index(), k.Trans(20,20),
                                    k.Vector(30,0), k.Vector(0,30), 2,2))
        metal = cell.shapes(layout.layer(1,0))
        metal.insert(k.Box(0,0,70,100))
        metal.insert(k.Box(70,0,100,100))
        metal.insert(k.Box(109,0,160,100))
        cell.shapes(layout.layer(1,5)).insert(k.Text("A", k.Trans(30,40)))
        cell.shapes(layout.layer(2,0)).insert(k.Polygon([k.Point(x,y) for x,y in
            [(0,0),(0,110),(70,110),(70,80),(100,80),(100,0)]]))
        cell.shapes(layout.layer(4,0)).insert(k.Box(300,0,320,100))
        layout.write(str(self.path))
        self.spec = {"layers": {"a":[1,0],"b":[2,0],"cut":[3,0],"block":[4,0]},
                     "labels":{"a":[1,5]}, "vias":{"cut":["a","b"]},
                     "rules":[{"type":"width_min","layer":"a","threshold":.01},
                              {"type":"spacing_self","layer":"a","threshold":.01},
                              {"type":"enclosed","layer":"cut","other_layer":"b","threshold":.005},
                              {"type":"separation","layer":"a","other_layer":"block","threshold":.01},
                              {"type":"no_overlap","layer":"a","other_layer":"block"}]}
        self.w = Window(self.path,self.spec,[-10,-10,200,120])
        self.ids = {p.bbox().left:i for i,p in enumerate(self.w.polys) if self.w.layers[i]=="a"}

    def test_array_and_polygon(self):
        w = self.w
        array = w.arrays()[0]
        self.assertEqual((array["rows"],array["columns"],array["pitch"]), (2,2,[30,30]))
        self.assertEqual(len([r for r in w.extract()["merged"] if r["layer"]=="a"]),2)
        self.assertIn("A", w.original[-1].values())
        with self.assertRaisesRegex(ValueError, "rigidly"):
            w.propose([{"ids":array["ids"][:1],"delta":[1,0]}])
        w.propose([{"ids":array["ids"],"delta":[1,0]}])
        with self.assertRaises(ValueError):
            w.propose([{"ids":array["ids"],"delta":[100,0]}])

    def test_topology_and_repair(self):
        moves = [[{"ids":[self.ids[x]],"delta":[dx,0]}] for x,dx in
                 [(70,1),(109,-10),(109,5),(109,1)]]
        result = select(self.w,moves)
        self.assertEqual(result["index"],3)
        self.assertEqual(len(result["rejected"]),2)
        self.assertTrue(all(r["agree"] for r in result["before"]+result["after"]))
        self.assertFalse(result["before"][1]["klayout"])

    def test_locked_and_units(self):
        w = Window(self.path,self.spec,[120,0,150,100])
        with self.assertRaisesRegex(ValueError, "boundary"):
            w.propose([{"ids":w.local,"delta":[1,0]}])
        with self.assertRaisesRegex(ValueError,"DBU"):
            Window(self.path,dict(self.spec,dbu_nm=2),[0,0,100,100])

    @unittest.skipUnless(os.getenv("RECT_CHECK"), "set RECT_CHECK")
    def test_cli_and_native(self):
        import json
        import subprocess
        import sys
        import yaml
        spec = self.path.with_suffix(".yaml")
        spec.write_text(yaml.safe_dump(self.spec, sort_keys=False))
        proposals = self.path.with_suffix(".json")
        proposals.write_text(json.dumps([[{"ids":[self.ids[109]], "delta":[1,0]}]]))
        cmd = [sys.executable, Path(__file__).resolve().parents[1]/"scripts/gds_window.py",
               spec, self.path, "--window", "-10","-10","200","120", "--candidates", proposals]
        r = subprocess.run(cmd, capture_output=True)
        self.assertNotEqual(r.returncode,0)
        self.assertFalse(r.stdout)
        data = json.loads(subprocess.check_output(cmd+["--native",os.environ["RECT_CHECK"]]))
        self.assertEqual(data["audit"]["status"],"accepted")
        self.assertTrue(data["audit"]["native"])

    def test_corner_and_pin_guards(self):
        from gate.window import topology
        polys = [k.Polygon(k.Box(0,0,10,10)),k.Polygon(k.Box(10,10,20,20))]
        with self.assertRaisesRegex(ValueError,"point contact"):
            topology(["a","a"],polys,{},[])
        with self.assertRaisesRegex(ValueError,"pin"):
            topology(["a"],polys[:1],{},[("a",k.Point(11,0),"A")])
        with self.assertRaisesRegex(ValueError,"short"):
            topology(["a"],polys[:1],{},[("a",k.Point(2,3),"A"),("a",k.Point(5,6),"B")])

    def test_negative_rules(self):
        for r in self.spec["rules"]:
            if "threshold" in r:
                r["threshold"] = .2
        self.spec["rules"][-1]["other_layer"] = "b"
        w = Window(self.path,self.spec,[0,0,200,120])
        rows = differential(w,w.polys)
        self.assertTrue(all(r["agree"] and not r["klayout"] for r in rows),rows)


@unittest.skipUnless(os.getenv("RECT_CHECK"), "set RECT_CHECK")
class WorkerTests(unittest.TestCase):
    def test_reuse_and_failure(self):
        _, bounds = fixture()
        boxes, _, bad = scene(random.Random(1),0)
        with Worker(os.environ["RECT_CHECK"]) as w:
            pid = w.proc.pid
            for data in ([boxes], [bad,boxes], [bad]):
                self.assertEqual(compare(w,bounds,data),9*len(data))
                self.assertEqual(w.proc.pid,pid)
            w.proc.kill()
            w.proc.wait()
            with self.assertRaises((RuntimeError, BrokenPipeError)):
                compare(w,bounds,[boxes])
            self.assertTrue(w.closed)


@unittest.skipUnless(k and os.getenv("SKY130_CELLS") and os.getenv("RECT_CHECK"),
                     "set SKY130_CELLS and RECT_CHECK for upstream GDS checks")
class RealCells(unittest.TestCase):
    def test_upstream(self):
        import hashlib
        from gate import load_yaml
        root = Path(os.environ["SKY130_CELLS"])
        spec = load_yaml(Path(__file__).resolve().parents[1]/"examples/sky130_window.yaml")
        samples = [
            ("inv", "18a9cfa399957c7c7b5fc75175e03fc921d56ecc6b8de8fae34ba301bb7914c4",14,3,4),
            ("nand2", "4e7fa6255df901f59151791d6e8ff4c421b63c1ea3822d6d5d25b48221782a3a",13,3,5),
            ("dfxtp", "2b0eaaeedd5b7b2c359942098aee0cef69387108e02e10bc09940680e4cc7ec3",17,16,5),
        ]
        with Worker(os.environ["RECT_CHECK"]) as worker:
            for name, digest, count, cuts, pins in samples:
                path = root/name/f"sky130_fd_sc_hd__{name}_1.gds"
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),digest)
                w = Window(path,spec,[0,0,1300,2720])
                self.assertEqual(len(w.local),count)
                self.assertEqual(len(w.original[-1]),pins)
                self.assertEqual([a["columns"] for a in w.arrays()],[cuts,cuts])
                checks = differential(w,w.polys,worker)
                self.assertEqual(len(checks),5)
                self.assertTrue(all(r["agree"] and r["applicable"] for r in checks))
                self.assertEqual([r["klayout"] for r in checks],
                                 [True,name != "dfxtp",True,False,False])
