"""Prepare, preregister, route, or replay SV3. Preparation cannot call the router."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations, product
import json
import math
from pathlib import Path
import random
from statistics import median, mean

from infer import (ARCHIVE, HERE, METHODS, ROOT, encoded, require, sha_file, verify)
from circuits import Graph, OUT, TASKS, build, route, screen_context
import choice
import designs
from screen import read, write

DATA = HERE / "records"
RESULTS = OUT / "data"
TRAIN = ("data/linux-x64/train.csv", "data/linux-x64/test.csv", "data/transfer/routes.csv")
INPUTS = ("scripts/choice.py", "scripts/screen.py", "scripts/transfer.py", "scripts/designs.py",
          "scripts/ci-toolchain.sh", "benchmark/recoding/protocol.md", "benchmark/recoding/infer.py",
          "benchmark/recoding/circuits.py", "benchmark/recoding/study.py", "benchmark/recoding/score.cpp")
SEEDS = tuple(f"seed_{s}_ps" for s in designs.SEEDS)
COLUMNS = ("task", "method", "rtl_sha256", "sat", "exhaustive", "ticks", "depth", "gates",
           "cone_sha256", "adders", "lut", "carry", "netlist_sha256")


def grouped(rows):
    group = {}
    for r in rows:
        methods = group.setdefault(r["task"],{})
        require(r["sat"]=="pass" and r["method"] not in methods, "duplicate or unproved")
        methods[r["method"]] = r
    return group


def features(here):
    rows = read(here/"features.csv")
    require([(r["task"],r["method"]) for r in rows]==list(product(TASKS,METHODS)), "frame")
    for row in rows:
        require(tuple(row)==COLUMNS and row["exhaustive"]=="65536", "unexpected fields")
        g = Graph(*TASKS[row["task"]],row["method"])
        require(row["rtl_sha256"]==designs.sha(g.render().encode())
                and int(row["adders"])==g.adders, "different program")
        require(all(int(row[k])>=0 for k in choice.FEATURES)
                and int(row["depth"])>0 and int(row["ticks"])>0, "invalid cost")
        for col in ("cone_sha256","netlist_sha256"):
            require(len(row[col])==64 and int(row[col],16)>=0, "digest")
    return rows


def weights():
    x,y = [],[]
    data = grouped([r for f in TRAIN for r in read(ROOT/f)])
    require(len(data)==32 and not set(data).intersection(TASKS), "training set")
    for group in data.values():
        require(set(group)==set(designs.METHODS),"incomplete calibration")
        base = group["direct"]
        for m, row in group.items():
            if m=="direct":
                continue
            x.append(choice.vec(row,base)[:len(choice.FEATURES)])
            y.append(math.log(int(row["route_ps"])/int(base["route_ps"]))-choice.prior(row,base))
    return choice.solve(x,y)


def draw(task,options):
    return min(options,key=lambda m:designs.sha(f"sv3-draw|{task}|{m}".encode()))


def predict(here):
    replies = verify()["tasks"]
    w = weights()
    records = {}
    for task,g in grouped(features(here)).items():
        model = replies[task]
        base = g["direct"]
        ratios = {}
        for m,r in g.items():
            values = choice.vec(r,base)[:len(w)]
            residual = math.fsum(u*v for u,v in zip(w,values))
            ratios[m] = round(math.exp(choice.prior(r,base)+residual),9)
        def small(name,options=METHODS):
            return min(options,key=lambda m:int(g[m][name]))
        choices = dict(qwen_rotated=model["chosen"], qwen_first=model["replies"][0]["pick"],
                       residual=min(METHODS,key=ratios.get), draw=draw(task,METHODS),
                       textbook=small("adders",("binary","signed")), depth=small("depth"),
                       ticks=small("ticks"), lut=small("lut"), **{m:m for m in METHODS})
        records[task] = dict(x=TASKS[task][0], y=TASKS[task][1], ratios=ratios, picks=choices,
                             reference_alternative=draw(task,METHODS[1:]))
    return dict(schema="sv3-preroute-1", evidence="fpga_prediction", device_tested=False,
                model_sha256=sha_file(ARCHIVE),features_sha256=sha_file(here/"features.csv"),
                inputs={f:sha_file(ROOT/f) for f in INPUTS+TRAIN},features=choice.FEATURES,
                weights=[round(v,12) for v in w], tasks=records)


def check_freeze(here):
    prediction = predict(here)
    require(encoded(prediction) == (DATA/"lock.json").read_bytes(), "forecast differs")
    require((here/"features.csv").read_bytes()==(DATA/"features.csv").read_bytes(),
            "features differ from freeze")
    return prediction


def fit_result(losses, base, picks):
    delta = [(a-b)*100 for a,b in zip(losses,base)]
    rng = random.Random(303)
    n = len(delta)
    # Reuse the same indices for every selector.
    boot = sorted(sum(delta[rng.randrange(n)] for _ in range(n))/n for _ in range(10000))
    leave = [(math.fsum(delta)-d)/(n-1) for d in delta]
    return dict(best=sum(x==0 for x in losses), switched=sum(a!="direct" for a in picks),
                mean_regret_pct=round(100*mean(losses),6), worst_regret_pct=round(100*max(losses),6),
                mean_difference_pp=round(mean(delta),6),
                bootstrap_95_pp=[round(boot[i],6) for i in (249,9749)],
                leave_one_out_pp=[round(min(leave),6),round(max(leave),6)])


def comparison(g, pair, task, drawn):
    a,b = pair
    delta = {k:int(g[a][k])-int(g[b][k]) for k in ("ticks","depth","route_ps",*SEEDS)}
    def flag(x,y):
        if delta[x]*delta[y] == 0:
            return "tie"
        return "reversal" if delta[x]*delta[y]<0 else "retained"
    return dict(task=task, first=a, second=b, reference_draw=int(a=="direct" and b==drawn),
                same_cone=int(g[a]["cone_sha256"]==g[b]["cone_sha256"]),
                opposite_seed_signs=int(min(delta[s] for s in SEEDS)<0<max(delta[s] for s in SEEDS)),
                ticks_depth=flag("ticks","depth"), ticks_route=flag("ticks","route_ps"),
                depth_route=flag("depth","route_ps"), **{"delta_"+k:v for k,v in delta.items()})


def score(here):
    pred = check_freeze(here)
    model = verify()["tasks"]
    rows = read(here/"routes.csv")
    require(len(rows)==48, "incomplete routing")
    for f,r in zip(features(here),rows):
        require(tuple(r)==(*COLUMNS,*SEEDS,"route_ps") and all(r[k]==f[k] for k in f),
                "altered or reordered feature")
        times = [int(r[c]) for c in SEEDS]
        require(min(times)>0 and median(times)==int(r["route_ps"]), "seed median mismatch")
    losses, pairs = [],[]
    for t,g in grouped(rows).items():
        p = pred["tasks"][t]
        best = min(int(r["route_ps"]) for r in g.values())
        for rule,method in sorted(p["picks"].items()):
            period = int(g[method]["route_ps"])
            losses.append(dict(task=t,rule=rule,method=method,period_ps=period,best_ps=best,
                               regret=round(period/best-1,12)))
        pairs.extend(comparison(g,pair,t,p["reference_alternative"])
                     for pair in combinations(METHODS,2))

    base = [r["regret"] for r in losses if r["rule"]=="direct"]
    results = {}
    for rule in sorted(pred["tasks"][t]["picks"]):
        selected = [r for r in losses if r["rule"]==rule]
        results[rule] = fit_result([r["regret"] for r in selected],base,
                                   [r["method"] for r in selected])
    def census(rows):
        return {k:{status:sum(row[k]==status for row in rows)
                   for status in ("reversal","tie","retained")}
                for k in ("ticks_depth","ticks_route","depth_route")}
    replies = [r for d in model.values() for r in d["replies"]]
    summary = dict(schema="sv3-routing-1",evidence="fpga_routing_estimate",device_tested=False,
                   model_choices_stable=sum(d["stable"] for d in model.values()),
                   top_letters={c:sum(r["top_letter"]==c for r in replies) for c in "ABCD"},
                   all_pairs=census(pairs), reference_pairs=census([p for p in pairs if p["reference_draw"]]),
                   same_mapped_cone=sum(p["same_cone"] for p in pairs),
                   opposite_seed_signs=sum(p["opposite_seed_signs"] for p in pairs),selectors=results,
                   lock_sha256=sha_file(DATA/"lock.json"),routes_sha256=sha_file(here/"routes.csv"))
    return summary,pairs,losses


def emit(here,dest):
    summary,pairs,losses = score(here)
    dest.mkdir(exist_ok=True,parents=True)
    write(dest/"decisions.csv",losses)
    write(dest/"pairs.csv",pairs)
    (dest/"summary.json").write_bytes(encoded(summary))
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["prepare","freeze","evaluate","verify"])
    p.add_argument("--jobs",type=int,default=3,choices=range(1,9))
    a = p.parse_args()
    require(__debug__, "assertions required")
    if a.action=="verify":
        dest = ROOT / "build/recoding-audit"
        summary = emit(DATA,dest)
        for name in ("decisions.csv","pairs.csv","summary.json"):
            require((dest/name).read_bytes()==(DATA/name).read_bytes(),"changed result "+name)
        print(encoded(summary).decode())
        return
    if a.action=="freeze":
        record = predict(DATA)
        with (DATA/"lock.json").open("xb") as out:
            out.write(encoded(record))
        print(sha_file(DATA/"lock.json"))
        return

    require(not OUT.exists(), "use a separate clean build directory for each EDA phase")
    RESULTS.mkdir(parents=True)
    with screen_context(), ThreadPoolExecutor(max_workers=a.jobs) as pool:
        rows = list(pool.map(build,product(TASKS,METHODS)))
        write(RESULTS/"features.csv",rows)
        print("Proved and characterized",len(rows),"implementations",flush=True)
    if a.action=="prepare":
        return

    # Public prediction, source receipts and all feature bytes are checked
    # before launching the first routing job, including on prospective reruns.
    check_freeze(RESULTS)
    print("Verified lock before any routes",sha_file(DATA/"lock.json"),flush=True)
    with screen_context(), ThreadPoolExecutor(max_workers=a.jobs) as pool:
        write(RESULTS/"routes.csv",list(pool.map(route,rows)))
    summary = emit(RESULTS,RESULTS)
    for name in ("routes.csv","decisions.csv","pairs.csv","summary.json"):
        if (DATA/name).is_file():
            require((RESULTS/name).read_bytes()==(DATA/name).read_bytes(), "reproduction drift "+name)
    print(encoded(summary).decode())


if __name__=="__main__":
    main()
