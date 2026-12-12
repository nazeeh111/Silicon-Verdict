"""Audit the finite frame and publish paired uncertainty and opportunity costs."""
import argparse
from itertools import combinations
from statistics import median
from pathlib import Path
import json
from choice import check_commitment, dump, group_rows
from designs import METHODS, SEEDS, EXPERT, TASKS, TEST, TRAIN, sha, render, sample
from screen import read, write

METRICS = ("ticks","depth","route_ps")
PLACEMENTS = tuple(f"seed_{s}_ps" for s in SEEDS)


def cmp(x,y):
    return (x>y)-(x<y)


def audit(data):
    check_commitment(data)
    rows=read(data/"train.csv")+read(data/"test.csv")
    features=read(data/"features.csv")
    if len(rows)!=len(features) or len(rows)!=len(TASKS)*len(METHODS):
        raise ValueError("frame size")
    times=read(data/"settling.csv")
    if len(times)!=len(rows)*346:
        raise ValueError("settling coverage")
    for i,(row,raw) in enumerate(zip(rows,features)):
        if {k:row[k] for k in raw}!=raw or row["sat"]!="pass":
            raise ValueError("feature drift")
        task,method=row["task"],row["method"]
        if row["rtl_sha256"]!=sha(render(task,method).encode()):
            raise ValueError("generator drift")
        if int(row["sampled"])!=int(sample(task)==method):
            raise ValueError("draw drift")
        for k in (*METRICS,*PLACEMENTS,"gates","lut","carry"):
            row[k]=int(row[k])
            if row[k] < (0 if k=="carry" else 1):
                raise ValueError("invalid metric")
        if row["route_ps"]!=median(row[p] for p in PLACEMENTS):
            raise ValueError("period mismatch")
        t=times[346*i:346*(i+1)]
        if any(v["task"]!=task or v["method"]!=method or int(v["index"])!=j
               for j,v in enumerate(t)) or max(int(v["settle_tick"]) for v in t)!=row["ticks"]:
            raise ValueError("settling mismatch")
    return group_rows(rows,TASKS)


def census(groups,selection):
    pairs=[]
    for task,group in groups.items():
        for l,r in combinations(METHODS,2):
            a,b=group[l],group[r]
            deltas={k:a[k]-b[k] for k in (*METRICS,*PLACEMENTS)}
            tags=[k for k,v in selection.get(task,{}).items() if l=="direct" and v==r]
            if l=="direct" and r==sample(task) and not tags:
                tags=["sample"]
            lo=min(deltas[k] for k in PLACEMENTS)
            hi=max(deltas[k] for k in PLACEMENTS)
            pairs.append(dict(task=task,a=l,b=r,arm=tags[0] if tags else "census",
                              collapsed=int(a["cone_sha256"]==b["cone_sha256"]),
                              delta_ticks=deltas["ticks"],delta_depth=deltas["depth"],
                              delta_route_ps=deltas["route_ps"],seed_min_delta_ps=lo,
                              seed_max_delta_ps=hi,
                              seed_stable=int(lo>0 or hi<0)))
    return pairs


def compare(pairs,x,y):
    a,b="delta_"+x,"delta_"+y
    strict=[p for p in pairs if p[a]*p[b]!=0]
    reversals=[p for p in strict if p[a]*p[b]<0]
    return dict(pairs=len(pairs),resolved=len(strict),ties=len(pairs)-len(strict),
                reversals=len(reversals),
                fraction=round(len(reversals)/len(strict),6) if strict else None,
                stable_reversals=sum(p["seed_stable"] for p in reversals) if y=="route_ps" else None)


def decisions(groups, frozen):
    rows=[]
    for task in TEST:
        group=groups[task]
        winner=min(METHODS,key=lambda m:group[m]["route_ps"])
        optimum=group[winner]["route_ps"]
        conventional=min(("direct",)+EXPERT,key=lambda m:group[m]["route_ps"])
        for rule,m in {**frozen["tasks"][task]["picks"],"oracle_conventional":conventional,
                       "oracle_all":winner}.items():
            t=group[m]["route_ps"]
            regret=[group[m][p]/min(r[p] for r in group.values())-1 for p in PLACEMENTS]
            rows.append(dict(task=task,rule=rule,choice=m,oracle=winner,period_ps=t,
                             excess_ps=t-optimum,regret=round(t/optimum-1,8),
                             seed_min_regret=round(min(regret),8),seed_max_regret=round(max(regret),8)))
    return rows


def summarize(data,output):
    groups=audit(data)
    output.mkdir(parents=True,exist_ok=True)
    selection=json.loads((data/"selection.json").read_text())
    frozen=json.loads((data/"freeze.json").read_text())
    pairs=census(groups,selection)
    losses=decisions(groups,frozen)
    strata={"all":pairs,"sampled":[p for p in pairs if p["arm"]=="sample"],
            "pilot_sampled":[p for p in pairs if p["arm"]=="sample" and p["task"] in selection],
            "pilot_enriched":[p for p in pairs if p["arm"]=="enriched"],
            "distinct_cones":[p for p in pairs if not p["collapsed"]],
            "consistent_seeds":[p for p in pairs if p["seed_stable"]]}
    result={"evidence":"fpga_route_estimate",
            "units":{"ticks":"ideal unit delays","depth":"gate levels","route_ps":"ps"},
            "functions":len(groups),"implementations":len(groups)*len(METHODS),
            "seeds":list(SEEDS),"holdout":list(TEST),"train":list(TRAIN),
            "equal_cone_pairs":sum(p["collapsed"] for p in pairs),
            "by_stratum":{k:{x+"_vs_"+y:compare(v,x,y) for x,y in combinations(METRICS,2)}
                          for k,v in strata.items()},
            "average_regret":{k:round(sum(v["regret"] for v in losses if v["rule"]==k)/len(TEST),8)
                              for k in sorted({v["rule"] for v in losses})}}
    write(output/"pairs.csv",pairs)
    write(output/"regret.csv",losses)
    (output/"summary.json").write_bytes(dump(result))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--data",type=Path,default=Path("data"))
    p.add_argument("--out",type=Path,default=Path("build/report"))
    args=p.parse_args()
    s=summarize(args.data,args.out)
    print(s["by_stratum"]["all"],s["average_regret"])
