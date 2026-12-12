"""Analyze paired boundary intervals and learn a reusable period correction.

Accept complete replayable archives, never pre-aggregated spreadsheets. The learner
is intentionally small. There is no loaded model or implicit record of a test.
"""
import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
import random
from statistics import mean

from .model import (LANES, check_prediction, dumps, label, loads, number,
                    positive, require, sha)
from .reduce import summarize
from .model import screened_lanes

# The same order is reversed in each bank. Do not choose a copy after looking.
BANKS = (((2, 7), (3, 6), (4, 5)), ((8, 13), (9, 12), (10, 11)))
ARMS = ("direct","sampled","enriched")
PROTOCOL = "sv-paired-interval-v1"
FEATURES = ("logic_stages", "wire_fraction", "fanout", "clock_skew_ps")


def sign(v):
    return (v>0)-(v<0)


def good(bounds):
    return bounds is not None and all(positive(b) for b in bounds) and bounds[0]<=bounds[1]


def compare(pred, observed, left, right):
    """Require strict agreement twice, on the same die in the same replica order."""
    signs = []
    truth = []
    regret = []
    for a,b in zip(left,right):
        signs.append(sign(pred[a]-pred[b]))
        if not (good(observed[a]) and good(observed[b])):
            truth.append(0)
            continue
        lo,hi = observed[a]
        ol,oh = observed[b]
        truth.append(-1 if hi<ol else 1 if oh<lo else 0)
        if signs[-1] != 0:
            if signs[-1] == 1:
                lo,hi,ol,oh = ol,oh,lo,hi
            regret.append([max(0,lo/oh-1),max(0,hi/ol-1)])
    result = {"predicted":signs, "observed":truth, "regret_by_copy":None,
              "regret":None, "brier":None}
    if 0 in signs:
        result["status"]="prediction_tie"
    elif len(set(signs))!=1:
        result["status"]="prediction_discordant"
    else:
        if len(regret)==2:
            result["regret_by_copy"]=regret
            result["regret"]=[mean(bound) for bound in zip(*regret)]
        if any(not good(observed[k]) for k in left+right):
            result["status"]="missing_or_censored"
        elif 0 in truth:
            result["status"]="overlap"
        elif len(set(truth))!=1:
            result["status"]="replica_discordant"
        else:
            result["status"]="agrees" if signs[0]==truth[0] else "reversal"
    return result


def strict_fraction(records):
    counts=Counter(r["status"] for r in records)
    resolved=counts["agrees"]+counts["reversal"]
    return counts["reversal"]/resolved if resolved else None


def aggregate(rows, draws=10000):
    """Resample die clusters, preserving repeated conditions and per-die dependence."""
    clusters=defaultdict(list)
    for row in rows:
        clusters[row["die_id"]].append(row)
    ids=sorted(clusters)
    loo={k:strict_fraction([r for r in rows if r["die_id"]!=k]) for k in ids}
    frac=strict_fraction(rows)
    out={"devices":len(ids),"attempted":len(rows),"outcomes":dict(Counter(r["status"] for r in rows)),
         "strict_fraction":frac,"leave_one_out":loo,"bootstrap":None,
         "unresolved_bootstraps":None}
    valid=[r["regret"] for r in rows if r.get("regret") is not None]
    out["regret_count"]=len(valid)
    out["mean_regret_bounds"]=[mean(v) for v in zip(*valid)] if valid else None
    # No percentile bands in tiny or mostly unresolved cohorts.
    resolved=[k for k in ids if strict_fraction(clusters[k]) is not None]
    if len(resolved)<5:
        return out
    rng=random.Random(110211)
    bootstrap=[]
    for _ in range(draws):
        x=strict_fraction([r for k in rng.choices(ids,k=len(ids)) for r in clusters[k]])
        if x is not None:
            bootstrap.append(x)
    out["unresolved_bootstraps"]=draws-len(bootstrap)
    if len(bootstrap)>=0.95*draws:
        bootstrap.sort()
        out["bootstrap"]=[bootstrap[int((len(bootstrap)-1)*p)] for p in (.025,.975)]
    return out


def validate_freeze(f):
    check_prediction(f,"asic_silicon")
    require(f["endpoint"]=="two_edge_period" and label(f["process"]), "incompatible device study")
    require(f["role"] in ("calibration","prospective","original"),"study role")
    keys=set(map(str,LANES))
    for table in ("task","design_sha256","features"):
        require(set(f[table])==keys,"incomplete lanes")
    for bank in BANKS:
        require(len({f["task"][str(i)] for pair in bank for i in pair})==1, "mixed tasks")
        for i,j in bank:
            a,b=str(i),str(j)
            require(f["design_sha256"][a]==f["design_sha256"][b] and
                    f["lanes"][a]==f["lanes"][b], "nonmatching replicas")
            require(label(f["task"][a]),"bad task id")
    import re
    require(all(re.fullmatch("[0-9a-f]{64}",s) for s in f["design_sha256"].values()),
            "expected netlist-independent source digests")
    for k in keys:
        x=f["features"][k]
        require(set(x)==set(FEATURES) and all(number(v) for v in x.values()),"missing features")
        require(0<=x["wire_fraction"]<=1 and x["logic_stages"]>=0 and x["fanout"]>=0,
                "feature range")
    require(f.get("plans") and all(re.fullmatch("[0-9a-f]{64}",v) for v in f["plans"]),
            "missing plan digests")
    return f


def load_campaign(frozen,runs):
    frozen=Path(frozen)
    f=validate_freeze(loads(frozen.read_text()))
    seen=set()
    records=[]
    for folder in runs:
        folder=Path(folder)
        rows=summarize(folder,frozen)
        first=rows[0]
        require(first["evidence"]=="asic_silicon" and first["prediction_sha256"]==sha(frozen),
                "silicon-only campaign")
        require(first["plan_sha256"] in f["plans"],"uncommitted acquisition plan")
        unique=(first["device_id"],first["condition_id"])
        require(unique not in seen,"duplicate die and condition")
        seen.add(unique)
        lanes={r["lane"]:r for r in rows}
        require(set(lanes)==set(LANES),"incomplete run")
        obs={k:(r["fail_lower_ps"],r["pass_upper_ps"]) if r["status"]=="bracketed" else None
             for k,r in lanes.items()}
        records.append({"die_id":first["device_id"],"condition":first["condition_id"],
                        "lab":first["lab_id"],"run_sha256":first["run_sha256"],
                        "observed":obs,"status":{k:r["status"] for k,r in lanes.items()}})
    return f,records


def usable_intervals(record,blocked):
    """Require a measured bracket and an eligible status in every API."""
    status = record["status"]
    return {k:(record["observed"].get(k)
               if k not in blocked and status.get(k) == "bracketed" else None)
            for k in LANES}


def evaluate(f,records):
    blocked = screened_lanes(f)
    predictions={"extracted":{int(i):v for i,v in f["periods_ps"].items()}}
    if f.get("role")=="prospective":
        require(set(f.get("corrected_ps",{}))==set(map(str,LANES)) and
                all(positive(x) for x in f["corrected_ps"].values()),"missing corrected forecast")
        predictions["corrected"]={int(i):v for i,v in f["corrected_ps"].items()}
    by_group=defaultdict(list)
    for r in records:
        obs=usable_intervals(r,blocked)
        for bank in BANKS:
            t=f["task"][str(bank[0][0])]
            for arm,pair in zip(ARMS[1:],bank[1:]):
                for name,pred in predictions.items():
                    score=compare(pred,obs,bank[0],pair)
                    score.update(die_id=r["die_id"],lab=r["lab"],condition=r["condition"],
                                 run_sha256=r["run_sha256"],status_by_lane={
                                     k:("control_censored" if k in blocked else v)
                                     for k,v in r["status"].items()})
                    by_group[(name,t,arm)].append(score)
    return [{"rule":name,"task":task,"arm":arm,"pairs":rows,"summary":aggregate(rows)}
            for (name,task,arm),rows in sorted(by_group.items())]


def vector(f,k):
    v=f["features"][str(k)]
    return (1.0,math.log1p(v["logic_stages"])/4,v["wire_fraction"],
            math.log1p(v["fanout"])/4,v["clock_skew_ps"]/f["periods_ps"][str(k)])


def dot(w,x):
    return math.fsum(a*b for a,b in zip(w,x))


def train(f,records):
    """Penalize distance outside each measured interval in log-period space."""
    require(f["role"]=="calibration","not a calibration campaign")
    require(len({r["die_id"] for r in records})>=3,"need three distinct calibration dies")
    observations=defaultdict(list)
    blocked = screened_lanes(f)
    for r in records:
        obs=usable_intervals(r,blocked)
        for bank in BANKS:
            # No imputed endpoints or selective survival of one copy of an implementation.
            if not all(good(obs[k]) for pair in bank for k in pair):
                continue
            for pair in bank:
                for k in pair:
                    prior=f["periods_ps"][str(k)]
                    lo,hi=obs[k]
                    observations[r["die_id"]].append((vector(f,k),math.log(lo/prior),math.log(hi/prior)))
    require(len(observations)>=3,"insufficient complete calibration banks")
    n=sum(map(len,observations.values()))
    lamb=0.01
    # A conservative Lipschitz step for full-batch gradient descent on convex loss.
    bound=max(dot(x,x) for samples in observations.values() for x,_,_ in samples)
    w=[0.0]*(1+len(FEATURES))
    for j in range(20000):
        grad=[lamb*v for v in w]
        for samples in observations.values():
            for x,lo,hi in samples:
                p=dot(w,x)
                diff=(p-max(lo,min(p,hi)))/(len(samples)*len(observations))
                for i,v in enumerate(x):
                    grad[i]+=diff*v
        if max(map(abs,grad))<1e-9:
            break
        w=[v-g/(lamb+bound) for v,g in zip(w,grad)]
    else:
        raise ValueError("fit did not converge")
    return {"schema":"sv-period-calibration-v1","evidence":f["evidence"],"weights":w,
            "regularization":lamb,"observations":n,"training_dies":len(observations),
            "included_by_die":{d:len(s) for d,s in observations.items()},
            "tasks":sorted(set(f["task"].values())),"designs":sorted(set(f["design_sha256"].values())),
            "process":f["process"],"gds_sha256":f["gds_sha256"],"training_id":f["run_id"],
            "runs":sorted(r["run_sha256"] for r in records)}


def apply(model,f):
    require(model["schema"]=="sv-period-calibration-v1" and model["evidence"]==f["evidence"],
            "wrong evidence tier")
    require(f["role"]=="prospective" and f["process"]==model["process"],"wrong target")
    require(f["gds_sha256"]!=model["gds_sha256"] and f["run_id"]!=model["training_id"],
            "training layout overlap")
    require(not (set(f["task"].values())&set(model["tasks"])) and
            not (set(f["design_sha256"].values())&set(model["designs"])),"design or task overlap")
    w=model["weights"]
    require(len(w)==len(FEATURES)+1 and all(number(x) for x in w),"invalid fit")
    out={k:f["periods_ps"][k]*math.exp(dot(w,vector(f,k))) for k in f["periods_ps"]}
    return dict(f,corrected_ps=out)


def main():
    p=argparse.ArgumentParser()
    cmd=p.add_subparsers(dest="action",required=True)
    for action in ("evaluate","fit"):
        sub=cmd.add_parser(action)
        sub.add_argument("frozen",type=Path)
        sub.add_argument("runs",nargs="+",type=Path)
        sub.add_argument("--out",type=Path,required=True)
    a=cmd.add_parser("predict")
    a.add_argument("model",type=Path)
    a.add_argument("layout",type=Path)
    a.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    if args.action=="predict":
        f=validate_freeze(loads(args.layout.read_text()))
        result=apply(loads(args.model.read_text()),f)
        result["model_sha256"]=sha(args.model)
        result["target_layout_record_sha256"]=sha(args.layout)
    else:
        f,records=load_campaign(args.frozen,args.runs)
        if args.action=="fit":
            result=train(f,records)
        else:
            result={"schema":PROTOCOL,"evidence":"asic_silicon","run_id":f["run_id"],
                    "groups":evaluate(f,records)}
        result["prediction_sha256"]=sha(args.frozen)
    with args.out.open("x") as stream:
        stream.write(dumps(result)+"\n")


if __name__=="__main__":
    main()
