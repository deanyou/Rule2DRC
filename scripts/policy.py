"""One-shot imitation of bounded repair, evaluated before fallback."""
from time import perf_counter_ns
from collections import Counter
import random,json,sys
from sklearn.tree import DecisionTreeClassifier
from joint_bench import fixture
from gate.joint import solve_joint,audit


def cases(seed,count):
    rng=random.Random(seed)
    ir,bounds=fixture()
    for i in range(count):
        kind=["signal","congestion","coupled","unsat"][i%4]
        a=rng.randint(1,9)
        slack=[12,rng.randrange(a),-rng.randint(1,9),rng.randrange(a)][i%4]
        room=rng.randint(0,a-slack-1) if kind=="unsat" else max(0,a-slack)+rng.randint(1,12)
        w,h=rng.randint(30,100),rng.randint(50,120)
        b=w+10-a
        c=b+w+10+slack
        boxes=[[x,0,x+w,h] for x in (0,b,c,c+w+room)]
        yield kind,[10-a,10+slack,room],boxes


def teacher(ir,boxes):
    return solve_joint(ir,["m","m","m","block"],boxes,["lock","move","move","lock"],limit=27)


def label(r,boxes):
    if r["status"]=="unsat":
        return [-1,-1]
    if r["status"]!="repaired":
        raise RuntimeError(r)
    return [r["after"][i][0]-boxes[i][0] for i in (1,2)]


def run(out):
    ir,bounds=fixture()
    train=list(cases(42,4000))
    model=DecisionTreeClassifier(random_state=42)
    model.fit([x for _,x,b in train],[label(teacher(ir,b),b) for _,x,b in train])
    counts=Counter()
    with open(out,"x") as f:
        for kind,x,b in cases(73,1000):
            t=perf_counter_ns()
            r=teacher(ir,b)
            if r["status"]=="repaired" and not audit(bounds,b,r["after"],1)["accepted"]:
                raise RuntimeError("bad teacher")
            dt=perf_counter_ns()-t
            t=perf_counter_ns()
            pred=model.predict([x])[0].tolist()
            proposal=[box.copy() for box in b]
            for i,d in enumerate(pred,1):
                proposal[i][0]+=d
                proposal[i][2]+=d
            ok=min(pred)>=0 and sum(pred)<=27 and audit(bounds,b,proposal,1)["accepted"]
            mt=perf_counter_ns()-t
            expected=label(r,b)
            counts[kind,"direct"]+=int(ok)
            counts[kind,"exact"]+=int(pred==expected)
            counts[kind,"solver"]+=int(r["status"]=="repaired")
            print(json.dumps(dict(kind=kind,boxes=b,expected=expected,action=pred,accepted=ok,
                                  solver_ns=dt,model_ns=mt)),file=f)
    print(counts)


if __name__=="__main__":
    run(sys.argv[1])
