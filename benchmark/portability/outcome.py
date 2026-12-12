"""Score every choice and pair. The observational unit is a function."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from random import Random
from statistics import mean
import math

from flow import BASE, LIBS, METHODS, ORIENT, encoded, hashfile, require
from candidates import FROZEN
from forecast import joined, load, verify
from screen import write

COLUMNS = ("ticks","depth","fpga","ideal","routed")
VIEWS = tuple(f"{k}_{c}" for k in ORIENT for c in LIBS)
KEYS = ("ticks","depth","fpga","ideal")


def sign(value):
    return int(value>0)-int(value<0)


def contrast(group, a, b):
    delta = [(x-y)*100 for x,y in zip(group[a],group[b])]
    n = len(delta)
    result = dict(first=a,second=b,n=n)
    if n<2:
        return result
    rng=Random(404)
    dist=sorted(mean(delta[rng.randrange(n)] for _ in range(n)) for _ in range(10000))
    loo = [(math.fsum(delta)-v)/(n-1) for v in delta]
    return dict(result,mean_pp=round(mean(delta),6),
                leave_one_out_pp=[round(v,6) for v in (min(loo),max(loo))],
                paired_95_pp=[round(dist[i],6) for i in (249,9749)])


def compare(t,a,b,g,ref):
    one,two=g[a],g[b]
    col=COLUMNS+VIEWS
    signs={k:sign(one[k]-two[k]) for k in col}
    resolved={k:100*abs(one[k]-two[k])>min(one[k],two[k]) for k in col}
    stable = len({signs[k] for k in VIEWS})==1 and signs[VIEWS[0]]!=0
    return dict(task=t,first=a,second=b,reference=int(a=="direct" and b==ref),
                eligible=int(one["eligible"] and two["eligible"]),
                stable_six=int(stable),strong_all_six=int(stable and all(resolved[k] for k in VIEWS)),
                **{"delta_"+k:one[k]-two[k] for k in col},
                **{"strict_margin_"+k:int(resolved[k]) for k in col})


def census(pairs):
    result = {}
    comparisons = list(combinations(COLUMNS,2))+[(k,f"{s}_tt") for s in ORIENT for k in KEYS]
    comparisons += [("left_tt","right_tt")]
    for key1,key2 in comparisons:
        seen=Counter()
        for p in pairs:
            d = sign(p["delta_"+key1]*p["delta_"+key2])
            seen["pairs"] += 1
            seen["tie"] += d==0
            seen["strict"] += d!=0
            seen["reversed"] += d<0
            well = p["strict_margin_"+key1] and p["strict_margin_"+key2]
            seen["clear"] += int(bool(well))
            seen["clear_reversed"] += int(bool(well and d<0))
            if key2=="routed":
                seen["reversed_stable_six"] += int(d<0 and p["stable_six"])
                seen["clear_reversed_all_six"] += int(d<0 and p["strict_margin_"+key1]
                                                     and p["strong_all_six"])
        result[key1+"_vs_"+key2]=dict(seen)
    return result


def evaluate(folder,dest):
    forecast_hash=verify()
    forecast=load(FROZEN/"lock.json")["test"]
    data=load(folder/"physical.json")
    before=load(FROZEN/"before.json")
    require(data["tools"]==before["tools"] and
            [{k:v for k,v in r.items() if k!="routes"} for r in data["panel"]]==before["panel"],
            "different pre-layout cohort")
    rows,pairs,decisions=[],[],[]
    summary=dict(schema="sv4-assessment-1",evidence="asic_implementation_model",
                 device_tested=False,approved_for_manufacture=False,forecast_sha256=forecast_hash,
                 evaluation_sha256=hashfile(folder/"physical.json"),cohorts={})
    losses=defaultdict(list)
    switches=Counter()
    usable=[]
    for group,source in (("train",FROZEN/"train.json"),("test",folder/"physical.json")):
        pop = joined(group,source,physical=True)
        raw=load(source)
        lookup={(r["task"],r["method"]):r for r in raw["panel"]}
        allpairs=[]
        diag=Counter()
        for t,g in pop.items():
            for m,r in g.items():
                candidate=lookup[t,m]
                diag["preplacement_any_limit"] += candidate["ideal"]["limit_violations"]>0
                for side in ORIENT:
                    block=candidate["routes"][side]
                    diag["placements"]+=1
                    diag["routed_nets"]+=block["nets"]
                    diag["router_violations"]+=block["drc"]
                    diag["antenna"]+=block["antenna"]
                    diag["eligible"]+=block["eligible"]
                    for c in LIBS:
                        v=block["views"][c]
                        r[side+"_"+c]=v["period_fs"]
                        diag["timing_views"]+=1
                        diag["annotated_views"]+=v["signal_annotation"]
                        diag["negative_hold"]+=v["hold_fs"]<0
                        diag["post_any_limit"]+=v["limit_violations"]>0
                        diag["power_inouts"]+=v["power_inouts"]
                        diag["unresolved_checks"]+=v["missing_checks"]
                rows.append(dict(cohort=group,task=t,method=m,**r))
            alternative=min(METHODS[1:],key=lambda m:sha256(f"sv4-draw|{t}|{m}".encode()).digest())
            for a,b in combinations(METHODS,2):
                comparison=compare(t,a,b,g,alternative)
                allpairs.append(comparison)
                pairs.append(dict(cohort=group,**comparison))
            if group!="test":
                continue
            require(forecast[t]["reference"]==alternative,"reference sample")
            complete=all(row["eligible"] for row in g.values())
            if complete:
                usable.append(t)
            best=min(row["routed"] for row in g.values())
            for rule,m in sorted(forecast[t]["choices"].items()):
                cost=g[m]["routed"]
                loss=(cost-best)/best
                decisions.append(dict(task=t,rule=rule,method=m,cost_fs=cost,best_fs=best,
                    excess_fs=cost-best,regret=round(loss,12),complete=int(complete)))
                if complete:
                    losses[rule].append(loss)
                    switches[rule] += m!="direct"
        contradictions = [p for p in allpairs if p["delta_fpga"]*p["delta_routed"]<0]
        contradictions.sort(key=lambda r: (-abs(r["delta_routed"]),r["task"],r["first"],r["second"]))
        summary["cohorts"][group] = dict(checks=diag,all_pairs=census(allpairs),
                draw=census([p for p in allpairs if p["reference"]]),
                fpga_disagreements=[(p["task"],p["first"],p["second"]) for p in contradictions])
    summary.update(eligible=usable,primary_available=len(usable)==12,selectors={})
    for rule,v in losses.items():
        summary["selectors"][rule]=dict(n=len(v),best=v.count(0),switches=switches[rule],
            mean_regret_pct=round(100*mean(v),6),worst_regret_pct=round(100*max(v),6))
    summary["contrasts"]=[contrast(losses,a,b) for a,b in (("residual","ideal"),("fpga","signed"))]
    require(len(rows)==96 and len(pairs)==len(decisions)==144, "population")
    dest.mkdir(exist_ok=True,parents=True)
    for file,body in (("periods",rows),("pairs",pairs),("decisions",decisions)):
        write(dest/(file+".csv"),body)
    (dest/"summary.json").write_bytes(encoded(summary))
    return summary


def replay(folder,dest):
    summary=evaluate(folder,dest)
    for name in ("periods.csv","pairs.csv","decisions.csv","summary.json"):
        require((dest/name).read_bytes()==(folder/name).read_bytes(),"different SV4 "+name)
    print("Primary available",summary["primary_available"])
    print(summary["contrasts"])


if __name__=="__main__":
    replay(FROZEN,BASE.parents[1]/"build/sv4-replay")
