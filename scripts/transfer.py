"""Independent second prospective test on a locked task sample."""
import argparse
import concurrent.futures
from itertools import combinations
import json
import math
from pathlib import Path
import random
from statistics import median, mean

import screen
from choice import choose, dump, fit, predict
from designs import EXPERT, METHODS, TASKS, sha
from report import audit
from screen import read, write

ROOT = Path("build/transfer")
BASE = Path("data")
SOURCE = tuple(TASKS)
KEY = "sv2-frame"


def frame():
    skip={tuple(sorted(TASKS[t])) for t in SOURCE}
    pairs=[p for p in combinations(range(3,32,2),2) if p not in skip]
    pairs.sort(key=lambda c:sha(f"{KEY}|{c[0]}|{c[1]}".encode()))
    return {f"k{x:02d}x{y:02d}":(x,y) for x,y in pairs[:24]}


def guard(train):
    errors=[]
    for t,g in train.items():
        w=fit([h for k,h in train.items() if k!=t])
        pred=predict(w,g)
        errors.append(max(math.log(g[m]["route_ps"]/g["direct"]["route_ps"])-math.log(pred[m])
                          for m in METHODS))
    return [round(e,10) for e in errors]


def predict_all(data,folder):
    train=audit(data)
    w=fit(train.values())
    w0=json.loads((data/"freeze.json").read_text())["weights"]
    bounds=guard(train)
    cutoff=median(bounds)
    features=read(folder/"features.csv")
    if any("route_ps" in r for r in features) or len(features)!=len(frame())*len(METHODS):
        raise ValueError("invalid frame")
    tasks={}
    for task,coef in frame().items():
        g={r["method"]:r for r in features if r["task"]==task}
        if set(g)!=set(METHODS) or any(r["sat"]!="pass" for r in g.values()):
            raise ValueError("missing proof")
        obj=choose(g,w)
        m=obj["picks"]["ridge"]
        obj["picks"]["guarded"]=m if math.log(obj["period_ratio"][m])+cutoff<0 else "direct"
        obj["picks"]["frozen_sv1"]=choose(g,w0)["picks"]["ridge"]
        obj["coefficients"]=list(coef)
        tasks[task]=obj
    return {"schema":"sv-transfer-v1","evidence":"fpga_route_prediction",
            "features_sha256":sha((folder/"features.csv").read_bytes()),
            "previous":{n:sha((data/n).read_bytes()) for n in ("train.csv","test.csv","freeze.json")},
            "guard":round(cutoff,10),"errors":bounds,
            "weights":[round(v,10) for v in w],"tasks":tasks}


def score(folder):
    frozen=json.loads((folder/"freeze.json").read_text())
    if frozen!=predict_all(BASE,folder):
        raise ValueError("changed commitment")
    rows=read(folder/"routes.csv")
    features=read(folder/"features.csv")
    if len(rows)!=len(features) or any({k:r[k] for k in f}!=f for r,f in zip(rows,features)):
        raise ValueError("results do not match committed inputs")
    for r in rows:
        if int(r["route_ps"])!=median(int(r[f"seed_{s}_ps"]) for s in screen.SEEDS):
            raise ValueError("inconsistent period")
    decisions=[]
    for t in frame():
        times={r["method"]:int(r["route_ps"]) for r in rows if r["task"]==t}
        best=min(times.values())
        p=frozen["tasks"][t]["picks"]
        for rule,m in {**p,"oracle_conventional":min(("direct",)+EXPERT,key=times.get),
                       "oracle_all":min(METHODS,key=times.get)}.items():
            decisions.append(dict(task=t,rule=rule,method=m,period_ps=times[m],best_ps=best,
                                  regret=round(times[m]/best-1,9)))
    write(folder/"regret.csv",decisions)
    summary={}
    refs=[d["regret"] for d in decisions if d["rule"]=="direct"]
    for rule in sorted({d["rule"] for d in decisions}):
        sel=[d for d in decisions if d["rule"]==rule]
        v=[d["regret"] for d in sel]
        diff=[x-y for x,y in zip(v,refs)]
        rng=random.Random(73063)
        boot=sorted(sum(rng.choices(diff,k=len(diff)))/len(diff) for _ in range(10000))
        summary[rule]=dict(switches=sum(d["method"]!="direct" for d in sel),
                           hits=v.count(0),mean=round(mean(v),8),median=round(median(v),8),
                           worst=max(v),mean_minus_direct=round(mean(diff),8),
                           paired_bootstrap=[round(boot[249],8),round(boot[9749],8)])
    (folder/"summary.json").write_bytes(dump(summary))
    print(json.dumps(summary,indent=2))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("phase",choices=["prepare","route","score"])
    p.add_argument("--resume",action="store_true",help="reuse only locally completed synthesis in a trusted working directory")
    p.add_argument("--jobs",type=int,default=2)
    p.add_argument("--out",type=Path,default=ROOT/"data")
    args=p.parse_args()
    out=args.out
    if args.phase=="score":
        score(out)
        return
    out.mkdir(exist_ok=True,parents=True)
    screen.BUILD=ROOT
    cases=frame()
    TASKS.update(cases)
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        if args.phase=="prepare":
            if (out/"freeze.json").exists():
                raise SystemExit("refusing to overwrite transfer commitment")
            results=list(pool.map(lambda tm:screen.build(tm,args.resume),[(t,m) for t in cases for m in METHODS]))
            rows=[r[0] for r in results]
            for r in rows:
                r["netlist_sha256"]=sha((ROOT/r["task"]/r["method"]/"ice.json").read_bytes())
            write(out/"features.csv",rows)
            for t in cases:
                del TASKS[t]
            pred=predict_all(BASE,out)
            (out/"freeze.json").write_bytes(dump(pred))
            print("commitment",sha((out/"freeze.json").read_bytes()))
        else:
            for t in cases:
                del TASKS[t]
            if json.loads((out/"freeze.json").read_bytes())!=predict_all(BASE,out):
                raise ValueError("transfer prediction mismatch")
            TASKS.update(cases)
            rows=read(out/"features.csv")
            for r in rows:
                d=ROOT/r["task"]/r["method"]
                src=screen.render(r["task"],r["method"])
                if sha(src.encode())!=r["rtl_sha256"] or (d/"dut.v").read_text()!=src+screen.miter(r["task"])+screen.WRAP:
                    raise ValueError("RTL mismatch")
                if (d/"pins.pcf").read_text()!=screen.PCF:
                    raise ValueError("pin mismatch")
                if sha((d/"ice.json").read_bytes())!=r["netlist_sha256"]:
                    raise ValueError("netlist drift")
            write(out/"routes.csv",list(pool.map(screen.route,rows)))


if __name__=="__main__":
    main()
