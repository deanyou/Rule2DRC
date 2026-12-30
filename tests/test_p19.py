import os,tempfile,unittest
from pathlib import Path
import klayout.db as k
from gate.window import Window
from gate.native import Worker
from gate.automatic import export_verified
from gate import load_yaml
from gate.lvs import compare_inv

ROOT=Path(__file__).resolve().parents[1]


class Integration(unittest.TestCase):
    @unittest.skipUnless(os.getenv("RECT_CHECK"),"requires native")
    def test_shared(self):
        spec=dict(layers={"m":[1,0]},rules=[dict(type="width_min",layer="m",threshold=.01)])
        with tempfile.TemporaryDirectory() as folder, Worker(os.environ["RECT_CHECK"]) as worker:
            src,dst=[Path(folder)/f for f in ("a.gds","b.gds")]
            l=k.Layout()
            top=l.create_cell("top")
            master=l.create_cell("shared")
            master.shapes(l.layer(1,0)).insert(k.Box(0,0,20,20))
            for x in [0,100]:
                top.insert(k.CellInstArray(master.cell_index(),k.Trans(x,0)))
            l.write(str(src))
            w=Window(src,spec,[-1,-1,50,50])
            export_verified(src,dst,spec,w,[dict(ids=w.local,delta=[5,0])],worker)
            r=Window(dst,spec,[-1,-1,150,50])
            self.assertEqual(sorted(p.bbox().left for p in r.polys),[5,100])
            l=k.Layout()
            l.read(str(dst))
            self.assertEqual(l.cells(),3)

    @unittest.skipUnless(os.getenv("INV_SPICE"),"requires pinned spice")
    def test_lvs(self):
        p=Path(os.environ["SKY130_CELLS"])/"inv/sky130_fd_sc_hd__inv_1.gds"
        ref=Path(os.environ["INV_SPICE"])
        w=Window(p,load_yaml(ROOT/"examples/sky130_repair.yaml"),[-500,-500,2000,4000])
        self.assertTrue(compare_inv(w,p,ref))
        with tempfile.TemporaryDirectory() as d:
            bad=Path(d)/"bad.spice"
            bad.write_text(ref.read_text().replace("VGND A Y","VGND Y Y"))
            self.assertFalse(compare_inv(w,p,bad))

    def test_claim_binding(self):
        from rule_ir import compile_ir
        from gate.certificate import emit,verify
        ir=compile_ir(dict(layers={"a":[1,0]},rules=[dict(type="width_min",layer="a",threshold=.01)]))
        source=dict(before=[[0,0,9,10]],layers=["a"])
        good=dict(after=[[0,0,10,10]])
        bad=dict(after=source["before"])
        self.assertIn("(9 : Int) ≥ 10",emit(bad,ir,source))
        self.assertNotEqual(emit(good,ir,source),emit(bad,ir,source))
        with self.assertRaises(FileNotFoundError):
            verify(good,ir,source,"/nonexistent/lean")
