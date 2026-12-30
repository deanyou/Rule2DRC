"""Deterministic rail perturbations. Store recipes and independent outcomes."""
import json,sys,hashlib,time,random,tempfile
from pathlib import Path
from multiprocessing import Pool
from multiprocessing.util import Finalize
import klayout.db as k
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gate import load_yaml
from gate.native import Worker
from gate.automatic import automatic,export_verified
from gate.window import Window


def nets(w):
    groups={}
    for i,(layer,p) in enumerate(zip(w.layers,w.polys)):
        n=w.original[0][i]
        groups.setdefault(n,[]).append((layer,str(p) if layer=="li" else ""))
    return sorted((w.original[3].get(n,""),sorted(items)) for n,items in groups.items())


worker=None
def batch(job):
    global worker
    root,binary,path,split,num=job
    if worker is None:
        worker=Worker(binary)
        Finalize(None,worker.close,exitpriority=10)
    src=Path(root)/path
    spec=load_yaml(ROOT/"examples/sky130_repair.yaml")
    box=[-1000,-1000,100000,5000]
    golden=nets(Window(src,spec,box))
    rows=[]
    with tempfile.TemporaryDirectory() as folder:
        inp=Path(folder)/"input.gds"
        dst=Path(folder)/"output.gds"
        for n in range(num):
            ly=k.Layout()
            ly.read(str(src))
            top=ly.top_cell()
            kind=("via","edge","mixed")[n%3]
            i=n//3
            dx=(i//5-3)*5
            dy=130+5*(i%5)
            trim=130+5*(i%13)
            if kind!="edge":
                for s in list(top.shapes(ly.layer(67,44)).each()):
                    if s.bbox().bottom==2635:
                        s.transform(k.Trans(dx,dy))
            if kind!="via":
                for s in list(top.shapes(ly.layer(68,20)).each()):
                    b=s.bbox()
                    if b.bottom==-240:
                        s.box=k.Box(b.left+dx,b.bottom+trim,b.right+dx,b.top)
            ly.write(str(inp))
            row=dict(path=path,split=split,id=n,kind=kind,dx=dx,dy=dy,trim=trim)
            stages={}
            def stamp(name):
                nonlocal last
                now=time.perf_counter()
                stages[name]=round((now-last)*1000,4)
                last=now
            start=last=time.perf_counter()
            try:
                w=Window(inp,spec,box)
                stamp("decode")
                operations={}
                prev=time.perf_counter_ns()
                def mark(key):
                    nonlocal prev
                    now=time.perf_counter_ns()
                    operations[key]=operations.get(key,0)+now-prev
                    prev=now
                w.trace=mark
                cpu=time.process_time_ns()
                r=automatic(w,worker,steps=1,cap=4)
                mark("decision")
                del w.trace
                row["solve_cpu_ms"]=round((time.process_time_ns()-cpu)/1e6,4)
                row["operations_ms"]={k:round(v/1e6,4) for k,v in operations.items()}
                stamp("solve")
                row["status"]=r["status"]
                if r["status"]=="accepted":
                    fresh=export_verified(inp,dst,spec,w,r["moves"],worker)
                    stamp("export_verify")
                    if nets(fresh)!=golden:
                        row["status"]="net_mismatch"
                    row["moves"]=r["moves"]
                    dst.unlink()
            except ValueError as exc:
                row.update(status="guard",error=str(exc))
            row["ms"]=round((time.perf_counter()-start)*1000,4)
            stamp("finish")
            row["stage_ms"]=stages
            rows.append(row)
    return rows


if __name__=="__main__":
    root,binary,out=sys.argv[1:]
    paths=[json.loads(l)["source"] for l in (ROOT/"datasets/sky130_via.jsonl").read_text().splitlines()]
    sums={p:h for h,p in (l.split() for l in (ROOT/"benchmarks/sky130.sha256").read_text().splitlines())}
    for p in paths:
        if hashlib.sha256((Path(root)/p).read_bytes()).hexdigest()!=sums[p]:
            raise ValueError(p)
    families=sorted({Path(p).parent.name for p in paths})
    random.Random(42).shuffle(families)
    test=set(families[::5])
    jobs=[(root,binary,p,"test" if Path(p).parent.name in test else "train",94+(i<36)) for i,p in enumerate(paths)]
    with Pool(int(__import__("os").environ.get("MIXED_WORKERS","8"))) as pool,open(out,"x") as f:
        for rows in pool.imap(batch,jobs):
            for row in rows:
                print(json.dumps(row,separators=(",",":")),file=f)
            f.flush()
        pool.close()
        pool.join()
