import os,unittest,tempfile,subprocess,shutil
from pathlib import Path
from gate import load_yaml
from gate.lvs import compare_hd
from gate.window import Window
from gate.native import Worker
from gate.automatic import automatic,export_verified

ROOT=Path(__file__).resolve().parents[1]


class Verification(unittest.TestCase):
    @unittest.skipUnless(shutil.which("lean"),"Lean 4 required")
    def test_proofs(self):
        for file in ("Geometry.lean","Joint.lean"):
            subprocess.run(["lean",str(ROOT/"proofs"/file)],check=True,capture_output=True)

    @unittest.skipUnless(os.getenv("SKY130_CELLS") and os.getenv("RECT_CHECK"),"external fixtures")
    def test_transistors(self):
        spec=load_yaml(ROOT/"examples/sky130_repair.yaml")
        box=[-500,-500,20000,4000]
        with Worker(os.environ["RECT_CHECK"]) as worker,tempfile.TemporaryDirectory() as d:
            for family in ("inv","nand2","nor2","mux2","dfxtp"):
                src=Path(os.environ["SKY130_CELLS"])/family/f"sky130_fd_sc_hd__{family}_1.gds"
                spice=src.with_suffix(".spice")
                w=Window(src,spec,box)
                self.assertTrue(compare_hd(w,src,spice))
                neg=Path(d)/"negative.spice"
                neg.write_text(spice.read_text().replace("l=150000u","l=155000u",1))
                self.assertFalse(compare_hd(w,src,neg))
                result=automatic(w,worker,steps=2,cap=32)
                dst=Path(d)/src.name
                fresh=export_verified(src,dst,spec,w,result["moves"],worker)
                self.assertTrue(compare_hd(fresh,dst,spice))
