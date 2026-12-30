import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gate import load_yaml
from gate.certificate import emit,verify
from gate.joint import solve_joint
from rule_ir import compile_ir

if __name__=="__main__":
    spec=compile_ir(load_yaml("examples/sky130_m1_rules.yaml"))
    scene=json.loads(Path("examples/joint_scene.json").read_text())
    source=dict(scene,before=scene["boxes"],locked=[0])
    answer=solve_joint(spec,scene["layers"],scene["boxes"],scene["modes"],hosts={(2,3):1},limit=55)
    candidate=dict(after=answer["after"])
    print(verify(candidate,spec,source))
    Path(sys.argv[1]).write_text(emit(candidate,spec,source))
    try:
        verify(dict(after=scene["boxes"]),spec,source)
    except ValueError:
        print("negative rejected")
    else:
        raise RuntimeError("unsound acceptance")
