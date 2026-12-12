"""Lock every selection before any held-out OpenROAD invocation."""
import argparse
from collections import defaultdict
from decimal import Decimal as D, localcontext
from hashlib import sha256
import json
from pathlib import Path

from flow import BASE, ROOT, METHODS, encoded, hashfile, require
from candidates import DEV, FROZEN, PHASES, census, inputs

SOURCES = [BASE/n for n in (
    "plan.md","design.sdc","route.tcl","read.tcl","engine.sh","flow.py","batch.py",
    "candidates.py","reader.py","forecast.py","outcome.py")]
SOURCES.extend(ROOT/n for n in (
    "scripts/ci-toolchain.sh","scripts/screen.py","scripts/designs.py","scripts/transfer.py",
    "benchmark/recoding/infer.py","benchmark/recoding/circuits.py","characterization/cmos5l.json"))
SOURCES.extend([DEV,*[FROZEN/n for n in ("train.json","before.json","fpga.csv",
                                        "training-run.json","prep-run.json")]])
FEATURES = ("ideal","fpga","depth","gates","lut")
LOCK = FROZEN/"lock.json"


def load(path):
    return json.loads(path.read_bytes())


def endpoint(row):
    return max(pt["views"]["tt"]["period_fs"] for pt in row["routes"].values())


def joined(group,file,fpga=None,physical=False):
    data = load(file)
    require(data["group"]==group and data["stage"]==("physical" if physical else "map")
            and data["evidence"]=="asic_implementation_model" and data["device_tested"] is False,
            "invalid evidence stage")
    require([(r["task"],r["method"]) for r in data["panel"]]==census(group), "missing combination")
    sets = defaultdict(dict)
    for f,item in zip(inputs(group,fpga),data["panel"]):
        require(f["rtl_sha256"]==item["rtl"] and item["proof"] is True and
                ("routes" in item)==physical, "correspondence")
        row = dict(ideal=item["ideal"]["period_fs"],fpga=int(f["route_ps"]),
                   **{k:int(f[k]) for k in ("depth","ticks","gates","lut","adders")})
        require(all(type(v) is int and v>0 for v in row.values()),"nonpositive predictor")
        if physical:
            row["routed"]=endpoint(item)
            row["eligible"]=all(x["eligible"] for x in item["routes"].values())
        sets[f["task"]][f["method"]] = row
    return sets


def logs(a,b):
    return [(D(a[k])/D(b[k])).ln() for k in FEATURES]


def fit(data):
    n = len(FEATURES)
    rows = [[D(i==j) for j in range(n)]+[D(0)] for i in range(n)]
    count = 0
    for task,g in data.items():
        b = g["signed"]
        for method,r in g.items():
            require(r["eligible"],"training lacks a qualified timing set: "+task+"/"+method)
            if method=="signed":
                continue
            x = logs(r,b)
            y = (D(r["routed"])/D(b["routed"])).ln()-x[0]
            for i,a in enumerate(x):
                for j,v in enumerate(x+[y]):
                    rows[i][j]+=a*v
            count+=1
    require(count==36,"training denominator")
    for j in range(n):
        pivot = rows[j][j]
        require(pivot>0,"ridge pivot")
        rows[j] = [v/pivot for v in rows[j]]
        for i in range(n):
            if i!=j:
                rows[i] = [u-rows[i][j]*v for u,v in zip(rows[i],rows[j])]
    return [row[-1] for row in rows]


def pick(group,t,w):
    scores = {}
    for m,v in group.items():
        x = logs(v,group["signed"])
        scores[m] = str(round((x[0]+sum(a*b for a,b in zip(w,x))).exp(),9))
    def first(k,allowed=METHODS):
        return min(allowed,key=lambda m:group[m][k])
    def draw(allowed):
        return min(allowed,key=lambda m:sha256(f"sv4-draw|{t}|{m}".encode()).digest())
    choices = {m:m for m in METHODS}
    choices.update({k:first(k) for k in ("ticks","depth","lut","fpga","ideal")})
    choices.update(residual=min(METHODS,key=lambda m:D(scores[m])),
                   textbook=first("adders",("binary","signed")),draw=draw(METHODS))
    return dict(coefficients=PHASES["test"][t],ratios=scores,choices=choices,
                reference=draw(METHODS[1:]))


def prediction():
    with localcontext() as ctx:
        ctx.prec = 50
        train = joined("train",FROZEN/"train.json",physical=True)
        new = joined("test",FROZEN/"before.json")
        w = fit(train)
        require(load(FROZEN/"train.json")["tools"]==load(FROZEN/"before.json")["tools"],
                "asymmetric calibration")
        return encoded(dict(schema="sv4-forecast-1",stage="before_test_placement",device_tested=False,
            source_sha256={str(f.relative_to(ROOT)):hashfile(f) for f in SOURCES},
            features=FEATURES,weights=[str(round(v,16)) for v in w],training_tasks=list(train),
            test={name:pick(g,name,w) for name,g in new.items()}))


def verify(before=None,fpga=None):
    if before is not None:
        require(before.read_bytes()==(FROZEN/"before.json").read_bytes(),
                "mapped circuit or STA predictor differs from public freeze")
        require(fpga.read_bytes()==(FROZEN/"fpga.csv").read_bytes(),"FPGA rows changed")
    require(LOCK.read_bytes()==prediction(), "forecast or inputs changed")
    return hashfile(LOCK)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write",action="store_true")
    if p.parse_args().write:
        data = prediction()
        with LOCK.open("xb") as h:
            h.write(data)
    print("SV4 placement forecast",verify())
