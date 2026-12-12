"""Host-side paired scoring for a generated competition macro.

Run inside the emitted project. Nothing here connects to a device or publishes
a score. There is no path from the built-in self-test to a physical submission.
"""
import argparse
from pathlib import Path
import re
from statistics import mean

from bench import study
from bench.model import LANES, dumps, expected, loads, require, sha, screened_lanes

ROOT = Path(__file__).resolve().parent


def vehicle():
    data = loads((ROOT/"vehicle.json").read_bytes())
    require(data["schema"]=="sv-vehicle-v1" and data["role"] in ("practice","accepted")
            and data["approved_for_submission"] is False, "unrecognized vehicle")
    required = {"bench/model.py","bench/study.py","firmware/sv_board.py","oracle.json",
                "chip_score.py","src/project.v","test/protocol.v","test/tb.sv"}
    require(required<=set(data["checks"]), "incomplete vehicle inventory")
    for file,digest in data["checks"].items():
        target = ROOT/file
        require(target.resolve().is_relative_to(ROOT) and target.is_file()
                and not target.is_symlink() and sha(target)==digest, "changed input "+file)
    require(len(data["chosen"])==2 and len(data["lanes"])==16,"bank count")
    for pos, selection in enumerate(data["chosen"]):
        entry = selection["entry"]
        require(entry["forecast"]["stage"]=="die_pair" and selection["task"]==entry["task"],
                "wrong evidence or task")
        for k,pair in enumerate(study.BANKS[pos]):
            u,v = pair
            key = data["lanes"][u]
            impl = data["implementations"][key]
            require(key == data["lanes"][v] == f"set{pos}_design{k}"
                    and impl["task"]==entry["task"],"bank identity")
            if k==2:
                require(impl["method"]=="graph" and impl["source_sha256"]==entry["rtl_sha256"],
                        "selected RTL changed")
    return data


def identity(info):
    tables = dict(lanes={},task={},design_sha256={})
    for k in LANES:
        name = info["lanes"][k]
        item = info["implementations"][name]
        tables["lanes"][str(k)]=name
        tables["task"][str(k)]=item["task"]
        tables["design_sha256"][str(k)]=item["source_sha256"]
    return dict(tables,vehicle_sha256=sha(ROOT/"vehicle.json"),
                roster_sha256=info["roster_sha256"],rtl_sha256=info["checks"]["src/project.v"])


def check_physical(freeze):
    """Also called by the generated acquisition guard before arming a real bridge."""
    info=vehicle()
    require(info["role"]=="accepted","practice vehicle cannot enter a physical campaign")
    require(all(freeze.get(k)==v for k,v in identity(info).items()), "wrong vehicle or lane map")
    require(freeze.get("endpoint")=="two_edge_period" and freeze.get("plans")
            and "controls" in freeze, "missing period plan or control assessment")
    require(all(re.fullmatch("[a-f0-9]{64}",freeze.get(k,"")) for k in
                ("procedure_sha256","reaffirmation_sha256","signoff_sha256")),
            "bind the lab procedure, final approvals and reaffirmed forecasts")
    return info


def relative_error(period, bounds):
    lo,hi = bounds
    errors = (abs(period/lo-1),abs(period/hi-1))
    return [0 if lo<=period<=hi else min(errors),max(errors)]


def one_pair(forecast,direct,challenger):
    """An unresolved comparison has no binary score even if the loss is bounded."""
    require(forecast["stage"]=="die_pair","incompatible forecast")
    p=forecast["win_ppm"]/1000000
    require(0<=p<=1 and len(direct)==len(challenger)==2, "invalid trial")
    signs,errors,regrets=[],[],[]
    for d,g in zip(direct,challenger):
        if not study.good(d) or not study.good(g):
            signs.append("unavailable")
            errors.append(None)
            regrets.append(None)
            continue
        signs.append("graph" if g[1]<d[0] else "direct" if d[1]<g[0] else "overlap")
        pick,alt=(g,d) if p>0.5 else (d,g)
        regrets.append([max(0,pick[0]/alt[1]-1),max(0,pick[1]/alt[0]-1)])
        errors.append(dict(graph=relative_error(forecast["period_ps"],g),
                           direct=relative_error(forecast["direct_ps"],d)))
    result="copies_disagree"
    if "unavailable" in signs:
        result="unavailable"
    elif "overlap" in signs:
        result="overlap"
    elif len(set(signs))==1:
        result=signs[0]
    brier=(p-int(result=="graph"))**2 if result in ("graph","direct") else None
    average=None if None in regrets else [mean(v) for v in zip(*regrets)]
    return dict(outcome=result,brier=brier,signs=signs,regret_by_copy=regrets,
                regret=average,relative_period_error_by_copy=errors,
                choice="graph" if p>0.5 else "direct")


def campaign(frozen, runs, evidence, published):
    require(runs and sha(frozen)==published, "different published freeze or no runs")
    f=loads(frozen.read_bytes())
    info=check_physical(f)
    for label in ("signoff","procedure","reaffirmation"):
        require(sha(getattr(evidence,label))==f[label+"_sha256"], "different "+label)
    f2,records=study.load_campaign(frozen,runs)
    require(f==f2 and sha(frozen)==published,"changed prediction during replay")
    blocked=screened_lanes(f)
    rows=[]
    for record in records:
        observed=study.usable_intervals(record,blocked)
        for k,choice in enumerate(info["chosen"]):
            direct,_,graph=study.BANKS[k]
            entry=choice["entry"]
            score=one_pair(entry["forecast"],[observed[i] for i in direct],
                           [observed[i] for i in graph])
            rows.append(dict(score,task=entry["task"],entry_id=entry["id"],rule=choice["rule"],
                payload_sha256=entry["payload_sha256"],die=record["die_id"],
                condition=record["condition"],lab=record["lab"],raw_digest=record["run_sha256"],
                statuses={str(i):("control_censored" if i in blocked else record["status"][i])
                          for i in direct+graph}))
    return dict(schema="sv-open-die-replay-1",operator_and_origin_verified=False,
                publishable_without_review=False,freeze_sha256=published,
                vehicle_sha256=f["vehicle_sha256"],rows=rows)


def self_test():
    info=vehicle()
    for row in loads((ROOT/"oracle.json").read_bytes()):
        require(expected(row["a"],row["b"],8)==row["outputs"],"incorrect host oracle")
    for a in range(256):
        for b in range(256):
            v=expected(a,b,8)
            for n in (2,8):
                x,y=info["implementations"][info["lanes"][n]]["coefficients"]
                require(v[n:n+6]==[(x*a+y*b)&255]*6,"arithmetic error")
    p = dict(stage="die_pair",win_ppm=750000,period_ps=1100,direct_ps=1200)
    slow,fast=(1100,1200),(900,1000)
    for alt,expect in (([fast,fast],"graph"),([slow,fast],"overlap"),
                       ([None,fast],"unavailable"),([(1300,1400),fast],"copies_disagree")):
        row=one_pair(p,[slow,slow],alt)
        require(row["outcome"]==expect,"interval decision")
        require(row["brier"]==(0.0625 if expect=="graph" else None),"forecast score")
    row=one_pair(p,[fast,fast],[slow,slow])
    require(row["outcome"]=="direct" and row["brier"]==0.5625
            and row["regret"][0]>0 and row["regret"][1]>row["regret"][0],"reversal loss")
    require(one_pair(p,[fast,fast],[(1000,1150)]*2)["brier"] is None,"touching intervals")
    if info["role"]=="practice":
        try:
            check_physical(identity(info))
        except ValueError as exc:
            require("practice vehicle" in str(exc),"wrong practice rejection")
        else:
            raise RuntimeError("accepted a rehearsal")
    return dict(schema="sv-open-software-control", hardware_accessed=False, inputs=65536,
                tasks=[c["task"] for c in info["chosen"]],lane_map=identity(info))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="task",required=True)
    sub.add_parser("self-test")
    sub.add_parser("identity")
    score=sub.add_parser("replay")
    score.add_argument("frozen",type=Path)
    score.add_argument("runs",type=Path,nargs="+")
    for name in ("signoff","procedure","reaffirmation"):
        score.add_argument("--"+name,type=Path,required=True)
    score.add_argument("--published",required=True)
    a=p.parse_args()
    if a.task=="identity":
        print(dumps(identity(vehicle())))
    elif a.task=="self-test":
        print(dumps(self_test()))
    else:
        print(dumps(campaign(a.frozen,a.runs,a,a.published)))
