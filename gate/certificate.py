"""Concrete DBU proof obligations. Never treat an emitted file as an accepted proof."""
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .joint import bindings, validate


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


def emit(candidate,reference,source):
    """Bind a rectangle witness to the reference IR and source geometry."""
    grid=reference["grid_dbu"]
    boxes=candidate["after"]
    before=source["before"]
    layers=source["layers"]
    validate(boxes,grid)
    validate(before,grid)
    if len(before)!=len(boxes) or len(layers)!=len(boxes):
        raise ValueError("object count changed")
    hosts={(r,i):j for r,i,j in source.get("hosts",[])}
    obligations=[]
    for i in source.get("locked",[]):
        if type(i)!=int or not 0<=i<len(boxes):
            raise ValueError("invalid lock")
        obligations.extend((x-y,0,"=") for x,y in zip(boxes[i],before[i]))
    for rule,ids in bindings(reference,layers,hosts):
        x,y,u,v=boxes[ids[0]]
        d=rule.get("minimum_dbu",0)
        if type(d)!=int or d<0:
            raise ValueError("invalid threshold")
        if rule["type"]=="width_min":
            gaps=[u-x,v-y]
        else:
            a,b,c,e=boxes[ids[1]]
            if rule["type"]=="enclosed":
                gaps=[x-a,y-b,c-u,e-v]
            else:
                gaps=[max(a-u,b-v,x-c,y-e)]
        obligations.extend((gap,d,"≥") for gap in gaps)
    identity={key:digest(value) for key,value in
              zip(("candidate","reference","source"),(candidate,reference,source))}
    lines=["-- "+json.dumps(identity,sort_keys=True)]
    for i,(gap,d,op) in enumerate(obligations):
        lines.append(f"theorem dbu_{i} : ({gap} : Int) {op} {d} := by decide")
        lines.append(f"#print axioms dbu_{i}")
    return "\n".join(lines)+"\n"


def verify(candidate,reference,source,lean="lean"):
    text=emit(candidate,reference,source)
    with TemporaryDirectory() as folder:
        path=Path(folder)/"Proof.lean"
        path.write_text(text)
        result=subprocess.run([lean,str(path)],capture_output=True,text=True,timeout=60)
    if result.returncode or result.stdout.count("does not depend on any axioms")!=text.count("#print axioms"):
        raise ValueError("Lean rejected or incomplete axiom audit")
    return {"status":"passed","scope":"concrete DBU comparisons","proof_sha256":digest(text)}


def formalgen_bridge(record,candidate,reference,source,lean="lean"):
    """Require independent FormalGen acceptance as well as concrete Lean replay."""
    if not __debug__:
        raise RuntimeError("FormalGen assertions disabled")
    from formalgen.verification import accepted
    if not accepted(record,candidate,reference,source):
        raise ValueError("FormalGen rejection")
    return verify(candidate,reference,source,lean)
