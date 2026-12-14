"""Separation windows for disclosed estimates. No hardware period is authorized."""
import argparse
from collections import Counter
import json
from pathlib import Path

from asic.recurrence import archives,audit,evidence,followup,mass,monitor,replay
from manufacturing.comparison import CORNERS
from manufacturing.records import digest,formatted,require

BASE=Path(__file__).resolve().parent
MONITOR="151ba0d20568aa141bc9c5b500bfdfeaa450bf5b151b9abe40e1fa324b549bdd"
RECIPE=(("area","add_search"),("area1","add_search"),("clock35","add_search"),("two","model"))


def read_monitor():
    require(digest((archives.RECORDS/"feedback-monitor.json").read_bytes())==MONITOR,
            "different monitor audit")
    info,_=archives.read("feedback-monitor",["monitor.json","monitor-raw.json"])
    raw=replay.unpack(info["monitor-raw.json"])
    checks=info["monitor.json"]
    require(checks["physical"] is checks["authorized"] is False and checks["measure_edges_independently"],
            "monitor scope")
    result={}
    for key,data in replay.frozen().items():
        record=checks["layouts"][key]
        require(record["net"]==data["net"] and
                record["simulation"]["observed"]=={"normal":"THREE clocks REPORTED A7",
                                                    "late":"THREE clocks HIDDEN A3"} and
                record["simulation"]["requires_waveform"] is True and
                monitor.interpret(record["paths"],raw[key])==record["sta"],
                "missing third-clock fault")
        result[key]={}
        for v in CORNERS:
            first,second=[record["sta"][f"count{i}-{v}"]["required_fs"] for i in (1,2)]
            widths=record["widths"][v]
            for name,d in widths.items():
                require(d["pin_fs"]+d["opening_late_fs"]-d["closing_early_fs"]==d["sufficient_fs"],
                        "pulse width bound")
            result[key][v]=dict(second_fs=first,third_fs=second,
                third_is_static_limit=data["references"][v]==second,
                high_fs=widths["high"]["sufficient_fs"],low_fs=widths["low"]["sufficient_fs"])
    return result


def candidates():
    originals=replay.frozen()
    studies,_=mass.returned()
    prior,plan,_=followup.frozen()
    for layout,name in RECIPE:
        if layout=="two":
            item=plan["arms"][name]["choices"]["single_active"]
            answer=studies["results"][name]["single_active"]
            refs=item["references"]
            scores=answer["paths"]
        else:
            item=originals[layout]["arms"][name]["selected"]
            report=json.loads((archives.RECORDS/(layout+"-evaluation.json")).read_bytes())
            answer=report["outcomes"][name]
            refs=originals[layout]["references"]
            scores=report["paths"]
        require(answer["cleared"] and item["winner"]==1,"only the supported second-program choices")
        yield layout,name,item,refs,scores


def windows(item,refs,paths,name,counter):
    ranges={}
    residuals=[]
    for v in CORNERS:
        spans=[]
        for p in item["paths"]:
            lo,hi=audit.period(p,v)
            sta=paths[f"{name}-{v}-{p['lane']:02}"]["required_fs"]
            residuals.append(sta-hi)
            spans.append((lo,hi,sta))
        limit=counter[v]
        # Nominal GDS only. No uncertainty is added to the clock-width data
        # here. Require both polarities at 50 percent duty as a separate filter.
        floor=max(refs[v],2*max(limit["high_fs"],limit["low_fs"]))
        for j in range(2):
            first,second=spans[j],spans[2+j]
            ranges[f"{v}-copy{j+1}-sdf"]=[max(floor,second[1]),first[0]]
            ranges[f"{v}-copy{j+1}-sta"]=[max(floor,second[2]),first[2]]
        require(all(hi>lo for lo,hi in ranges.values()),"not ordered at zero radius")
    return ranges,residuals


def shared(spans):
    require(spans,"no intervals")
    return [max(lo for lo,hi in spans),min(hi for lo,hi in spans)]


def grid(ranges,margin_fs,step_ps):
    """Map open continuous intervals to closed integer grid-index ranges."""
    require(type(margin_fs) is int and margin_fs>=0 and type(step_ps) is int and step_ps>0,
            "positive step and nonnegative radius")
    step=1000*step_ps
    return {key:((lo+margin_fs)//step+1,(hi-margin_fs-1)//step)
            for key,(lo,hi) in ranges.items()}


def minimum(index):
    """Greedy hitting set with a disjoint subfamily as the lower bound."""
    if any(a>b for a,b in index.values()):
        return None
    pts=[]
    dual=[]
    for key in sorted(index,key=lambda k:(index[k][1],index[k][0],k)):
        lo,hi=index[key]
        if not pts or lo>pts[-1]:
            pts.append(hi)
            dual.append(key)
    require(all(any(lo<=v<=hi for v in pts) for lo,hi in index.values()),"missed case")
    require(all(index[a][1]<index[b][0] for a,b in zip(dual,dual[1:])),"overlapping certificate")
    return pts,dual


def solve(bounds,path_radius=25000,acquisition=0,step_ps=1):
    """First minimize grid size. Then maximize the distance to the nearer end."""
    require(type(path_radius) is type(acquisition) is int and min(path_radius,acquisition)>=0,
            "uncertainty sensitivity")
    r=path_radius+acquisition
    initial=grid(bounds,r,step_ps)
    target=minimum(initial)
    if not target:
        return dict(feasible=False,outside=[k for k,(lo,hi) in initial.items() if lo>hi])
    n=len(target[0])
    low,high=r,max(b-a for a,b in bounds.values())
    while high-low>1:
        mid=(low+high)//2
        solution=minimum(grid(bounds,mid,step_ps))
        if solution and len(solution[0])==n:
            low=mid
        else:
            high=mid
    points,_=minimum(grid(bounds,low,step_ps))
    points=[p*step_ps for p in points]
    exact=min(max(min(p*1000-a,b-p*1000) for p in points) for a,b in bounds.values())
    require(len(points)==n and exact==high,"reserve")
    return dict(feasible=True,settings_ps=points,minimum=n,disjoint=target[1],
                strict_radius_limit_fs=exact,additional_slack_fs=exact-r)


def panel():
    counters=read_monitor()
    results={}
    for layout,name,trial,refs,records in candidates():
        limits=counters[layout]
        bounds,delta=windows(trial,refs,records,name,limits)
        common={v:shared([b for k,b in bounds.items() if k.startswith(v)]) for v in CORNERS}
        margins={v:b-a-50000 for v,(a,b) in common.items()}
        sensitivity={}
        for radius in (0,5,10,15,20,25,50):
            sensitivity[str(radius)]={str(step):solve(bounds,acquisition=1000*radius,step_ps=step)
                                      for step in (1,5,10,25)}
        results[layout]=dict(arm=name,ab=trial["ab"],target=trial["target"],ranges_fs=bounds,
            sta_minus_sdf_upper_fs=delta,intersection_fs=common,room_after_25ps_fs=margins,
            one_period_any_corner=shared(list(common.values())),grids=sensitivity)
    return dict(schema="sv5-clock-grid-1",authorized=False,device_tested=False,evidence="model_diagnostic",
                monitor=counters,layouts=results)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    result=panel()
    target=BASE/"windows.json"
    if args.write:
        with target.open("xb") as f:
            f.write(formatted(result))
    require(formatted(result)==target.read_bytes(),"different windows")
    for k,r in result["layouts"].items():
        z=r["sta_minus_sdf_upper_fs"]
        print(k,r["room_after_25ps_fs"],"min/max outside",min(z),max(z),
              "grid",r["grids"]["0"]["1"])
