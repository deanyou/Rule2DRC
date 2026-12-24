import os
import random
import tempfile
import unittest
from pathlib import Path
from gate import load_yaml
from gate.joint import solve_joint, finite_moves, bindings
from gate.native import Worker
from rule_ir import compile_ir


class IncrementalTests(unittest.TestCase):
    def test_against_enumeration(self):
        rng = random.Random(12)
        ir = compile_ir(dict(layers={"m":[1,0]},rules=[
            dict(type="spacing_self",layer="m",threshold=.002)]))
        layers = ["m"]*3
        bounds = bindings(ir,layers,{})
        for _ in range(80):
            boxes = []
            for i in range(3):
                x,y = rng.randrange(10),rng.randrange(10)
                boxes.append([x,y,x+2,y+2])
            domain = [(i,j) for i in range(-2,3) for j in range(-2,3) if abs(i)+abs(j)<=2]
            ref = finite_moves(bounds,boxes,[[(0,0)],domain,domain],1)
            answer = solve_joint(ir,layers,boxes,["lock","move","move"],limit=2)
            expected = "unsat" if ref.get("cost_dbu",3)>2 else ref["status"]
            self.assertEqual(answer["status"],expected)
            if expected=="repaired":
                self.assertEqual(answer["cost_dbu"],ref["cost_dbu"])

    @unittest.skipUnless(os.getenv("SKY130_CELLS") and os.getenv("RECT_CHECK"),"external fixtures")
    def test_injected_array(self):
        import klayout.db as k
        from gate.automatic import automatic, export_verified
        from gate.window import Window
        spec = load_yaml(Path(__file__).resolve().parents[1]/"examples/sky130_repair.yaml")
        layout = k.Layout()
        layout.read(str(Path(os.environ["SKY130_CELLS"])/"inv/sky130_fd_sc_hd__inv_1.gds"))
        for shape in list(layout.top_cell().shapes(layout.layer(67,44)).each()):
            if shape.bbox().bottom > 1000:
                shape.transform(k.Trans(0,130))
        with tempfile.TemporaryDirectory() as folder, Worker(os.environ["RECT_CHECK"]) as worker:
            source,dest = [Path(folder)/name for name in ("bad.gds","good.gds")]
            layout.write(str(source))
            w = Window(source,spec,[1,2550,1379,3000])
            result = automatic(w,worker)
            self.assertEqual(result["status"],"accepted")
            self.assertEqual(result["cost_dbu"],15)
            self.assertEqual(result["moves"][0]["delta"],[0,-5])
            export_verified(source,dest,spec,w,result["moves"],worker)
            with self.assertRaises(ValueError):
                export_verified(source,dest,spec,w,result["moves"],worker)
