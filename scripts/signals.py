"""Sweep opposing internal M1 pad extensions on three pinned cells."""
from pathlib import Path
import sys,json,tempfile
import klayout.db as k
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gate import load_yaml
from gate.window import Window
from gate.automatic import automatic,export_verified
from gate.native import Worker
from gate.edges import edit


def run(root,binary):
    spec=load_yaml(ROOT/"examples/sky130_repair.yaml")
    with Worker(binary) as worker,tempfile.TemporaryDirectory() as folder:
        for name,edge,x in [("dfxtp_1",18,860),("dfxtp_2",18,860),("mux4_1",10,6865)]:
            src=root/name.split("_")[0]/f"sky130_fd_sc_hd__{name}.gds"
            for delta in range(0,41,5):
                ly=k.Layout()
                ly.read(str(src))
                changed=0
                for s in list(ly.top_cell().shapes(ly.layer(68,20)).each()):
                    edges=list(s.polygon.each_edge())
                    if len(edges)>edge and edges[edge].p1.x==x:
                        s.polygon=edit(s.polygon,edge,delta,0)
                        changed+=1
                if changed!=1:
                    raise ValueError("fixture drift")
                bad=Path(folder)/"input.gds"
                dst=Path(folder)/"fixed.gds"
                ly.write(str(bad))
                w=Window(bad,spec,[-500,-500,20000,4000])
                result=automatic(w,worker,steps=2,cap=32)
                if result["status"]=="accepted":
                    export_verified(bad,dst,spec,w,result["moves"],worker)
                    dst.unlink()
                print(json.dumps(dict(cell=name,extension=delta,status=result["status"],
                                      moves=result.get("moves"))))


if __name__=="__main__":
    run(Path(sys.argv[1]),sys.argv[2])
