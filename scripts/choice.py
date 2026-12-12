"""Predict relative period using paired within-function log residuals."""
import argparse
import json
import math
from pathlib import Path
from designs import (EXPERT, MODEL, METHODS, PILOT, TEST, TRAIN, sample, sha)
from screen import BUILD, read

FEATURES = ("ticks", "depth", "gates", "lut", "carry")
L2 = 1.0


def dump(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def group_rows(rows, tasks):
    result = {t:{} for t in tasks}
    for row in rows:
        task = row["task"]
        if task in result:
            method = row["method"]
            if row["sat"] != "pass" or method in result[task]:
                raise ValueError("duplicate or unproved candidate")
            result[task][method]=row
    for group in result.values():
        if set(group) != set(METHODS):
            raise ValueError("incomplete task")
    return result


def vec(row, base):
    # Model error in log(depth ratio), hence no intercept at the reference.
    return [math.log((float(row[k])+1)/(float(base[k])+1)) for k in FEATURES] + [
        float(row["method"]==m) for m in METHODS[1:]]


def prior(row, base):
    return math.log(float(row["depth"])/float(base["depth"]))


def solve(x, y):
    """Positive-definite ridge normal equations, small dense system."""
    if len(x)!=len(y) or not x:
        raise ValueError("training data missing")
    cols = list(zip(*x))
    dot = lambda a,b: math.fsum(i*j for i,j in zip(a,b))
    m = [[dot(a,b) + (L2 if i==j else 0) for j,b in enumerate(cols)] + [dot(a,y)]
         for i,a in enumerate(cols)]
    for i,row in enumerate(m):
        p = row[i]
        if not math.isfinite(p) or p <= 0:
            raise ValueError("invalid pivot")
        row[:] = [v/p for v in row]
        for j,other in enumerate(m):
            if i != j:
                other[:] = [v-other[i]*u for v,u in zip(other,row)]
    return [row[-1] for row in m]


def fit(groups, target="route_ps"):
    x,y = [],[]
    for group in groups:
        base = group["direct"]
        for name,row in group.items():
            if name=="direct":
                continue
            x.append(vec(row,base))
            y.append(math.log(float(row[target])/float(base[target]))-prior(row,base))
    return solve(x,y)


def predict(w,group):
    base=group["direct"]
    return {m:round(math.exp(prior(r,base)+math.fsum(a*b for a,b in zip(w,vec(r,base)))),9)
            for m,r in group.items()}


def choose(group, w):
    # Ties favor direct, then fixed source order, no routed results consulted.
    pred = predict(w,group)
    pick = lambda key,methods=METHODS: min(methods,key=lambda m:float(group[m][key]))
    return {"period_ratio":pred, "picks":{
        "direct":"direct", "ticks":pick("ticks"), "depth":pick("depth"),
        "lut":pick("lut"), "conventional":pick("depth",("direct",)+EXPERT),
        "ridge":min(METHODS,key=pred.get)}}


def select(groups):
    out={}
    for task in PILOT:
        rows=groups[task]
        draw=sample(task)
        def cost(m):
            d=[float(rows[m][k])/float(rows["direct"][k])-1 for k in ("ticks","depth","route_ps")]
            n=sum(x*y < 0 for i,x in enumerate(d) for y in d[:i])
            return -n,-(max(d)-min(d)),m
        pool=MODEL if draw in EXPERT else EXPERT
        out[task]={"sample":draw,"enriched":min(pool,key=cost)}
    return out


def commitment(out):
    train=group_rows(read(out/"train.csv"),TRAIN)
    test=group_rows(read(out/"features.csv"),TEST)
    if any("route_ps" in row or "seed_11_ps" in row for g in test.values() for row in g.values()):
        raise ValueError("holdout outcomes in features")
    w=fit(train.values())
    return {"schema":"sv-route-prediction-v1", "evidence":"fpga_route_prediction",
            "inputs":{p:sha((out/p).read_bytes()) for p in ("features.csv","train.csv","vectors.csv")},
            "tasks":{t:choose(g,w) for t,g in test.items()},
            "weights":[round(v,10) for v in w], "l2":L2,
            "features":list(FEATURES)+list(METHODS[1:]),
            "screen":select(train)}


def check_commitment(out):
    stored=json.loads((out/"freeze.json").read_bytes())
    if stored!=commitment(out):
        raise ValueError("prediction commitment mismatch")
    if stored["screen"]!=json.loads((out/"selection.json").read_bytes()):
        raise ValueError("chip selection mismatch")


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=BUILD/"data")
    out=p.parse_args().out
    pred=commitment(out)
    for name,payload in (("freeze.json",pred),("selection.json",pred["screen"])):
        path=out/name
        if path.exists() and path.read_bytes()!=dump(payload):
            raise SystemExit(f"refusing to replace {path}")
        path.write_bytes(dump(payload))
    check_commitment(out)
    print(dump(pred).decode())
