"""Predeclared second-edge sweep on a 36-register closed circuit.

The event is the modeled voltage at a specified pin. A setup violation is never
treated as a capture failure. Nothing in this module is an instrument command.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import math
import time

from manufacturing.records import require,formatted,digest
from . import cone as c
from . import simulator as s
from .reduce import Circuit

ALL=c.TARGET+list(range(16))+list(range(112,124))
SOURCES=[k-1 for k in c.TARGET]
BASE={"ff":(700,160),"tt":(900,240),"ss":(1400,320)}
GUARD=5000
PLAN=c.HOME/"capture-plan.md"
LABELS=("good","wrong","ambiguous","invalid")


def coarse(corner):
    start,step=BASE[corner]
    return [start+step*i for i in range(7)]


def tag(quality,p):
    require(quality in c.SETTINGS and type(p) is int and 700<=p<=5000,"trace key")
    return f"{quality}-{p:04}"


def expected(bit,count):
    # Independent closed form on the retained DSP states A=205, B=2.
    if not count:
        word=160 if bit>=120 else 2
    elif bit>=120:
        word=159+(1<<count)
    elif bit<8:
        word=205
    elif bit<16 or bit>=112:
        word=207 if count==1 else 2
    else:
        word=(25**count*2+21*205*sum(25**j for j in range(count)))%256
    return (word>>(bit%8))&1


def sample(data,columns,meta,*,declared_highs=None):
    """Retain diagnostics for failed, irregular and ambiguous events."""
    require(meta["registers"]==sorted(ALL+SOURCES) and len(meta["registers"])==36
            and meta["cells"]==458 and meta["clock_ps"]==250,"scope of capture")
    pos={k:i+1 for i,k in enumerate(columns)}
    end=meta["limit_ps"]
    v=float(s.VIEWS[meta["corner"]][0])
    require(data[0][0]==0 and abs(data[-1][0]*1e12-end)<.1,"incomplete analysis")
    p=meta["period_ps"]
    launch=meta.get("first_ps",c.FIRST)
    clocks={}
    def pairs(key):
        up=c.edges(data,pos[key],v,True,0,end)
        down=c.edges(data,pos[key],v,False,0,end)
        ok=(len(up)==len(down)==5 and all(a<b for a,b in zip(up,down))
            and all(b<a for a,b in zip(up[1:],down)))
        clocks[key]=dict(rises_fs=[round(t*1000) for t in up],falls_fs=[round(t*1000) for t in down],
                         ordered=ok)
        return up,down,ok

    periods=c.preparation(launch)[0]+[launch,launch+p]
    rise,fall,ok=pairs("clk")
    widths=[1000,1000,1000,min(1000,p/2),min(1000,p/2)]
    if declared_highs is not None:
        require("replay_source" in meta and len(declared_highs)==2
                and 0<declared_highs[0]<p and 0<declared_highs[1]<3500,
                "invalid replay pulse widths")
        widths[3:]=declared_highs
    top_ok=ok and all(abs(x-y)<.1 and abs(z-y-w)<.1
                      for x,y,z,w in zip(rise,periods,fall,widths))
    states={}
    bad_first=[]
    bad_controls=[]
    final={}
    for bit in meta["registers"]:
        key=str(bit)
        q=pos[key+"_Q"]
        local,_,ordered=pairs(key+"_CLK")
        before=c.level(data,q,v,launch-400)
        first=c.level(data,q,v,local[4]-100) if ordered and local[4]>100 else None
        a,b=[c.level(data,q,v,launch+p+d) for d in (2700,3300)]
        states[key]=[before,first,a,b]
        if before!=expected(bit,0) or first!=expected(bit,1):
            bad_first.append(bit)
        final[bit]=a if a==b else None
        if bit not in c.TARGET+SOURCES and final[bit]!=expected(bit,2):
            bad_controls.append(bit)
    malformed=[k for k,r in clocks.items() if not r["ordered"]]
    valid=top_ok and not bad_first and not bad_controls and not malformed
    observed={}
    for lane in c.LANES:
        def category(k):
            if not valid:
                return "invalid"
            if final[k] is None:
                return "ambiguous"
            return "good" if final[k]==expected(k,2) else "wrong"
        low=category(8*lane)
        high=category(8*lane+1)
        observed[str(lane)]=dict(target=high,low=low,both=high==low=="good")
    return dict(qualified=valid,clock=clocks,top_ok=top_ok,malformed=malformed,
                control_errors=bad_controls,initial_errors=bad_first,states=states,
                observed=observed,rail_aj=c.charge(data,pos["current"],v,launch-500,end-200),
                window_ps=[launch-500,end-200])


def lane_result(wave,lane):
    return wave["observed"][str(lane)]["target"]


def bracket(measured,lane):
    by={p:lane_result(row,lane) for p,row in measured.items()}
    require(set(by.values())<=set(LABELS),"observations")
    if by.get(GUARD)!="good":
        return "bad_guard",None,None
    good=[p for p,v in by.items() if v=="good"]
    bad=[p for p,v in by.items() if v=="wrong"]
    if not bad:
        return "left_censored",None,min(good)
    lo,hi=max(bad),min(good)
    if hi<lo:
        return "nonmonotone",lo,hi
    if any(lo<p<hi and by[p] in ("invalid","ambiguous") for p in by):
        return "interrupted",lo,hi
    return ("resolved" if hi-lo<=20 else "coarse"),lo,hi


def midpoint(measured):
    result=set()
    for k in c.LANES:
        status,lo,hi=bracket(measured,k)
        if status=="coarse":
            point=(lo+hi)//2
            require(point not in measured,"repeated midpoint")
            result.add(point)
    return sorted(result)


def refine(measured):
    probes=set()
    for k in c.LANES:
        status,lo,hi=bracket(measured,k)
        if status=="resolved":
            probes.update((lo,hi))
    return sorted(probes)


def conclude(base,fine):
    require(set(fine)==set(refine(base)),"missing refined observations")
    lanes={}
    for k in c.LANES:
        state,lo,hi=bracket(base,k)
        if state=="resolved":
            # Recheck the bracket for this lane using every fine observation.
            failures=[p for p,f in fine.items() if
                    (p<=lo and lane_result(f,k)!="wrong") or
                    (p>=hi and lane_result(f,k)!="good")]
            # A missing reference outside this pair's endpoints does not
            # invalidate the pair unless it contradicts a resolved bound.
            failures=[p for p in failures if p in (lo,hi) or
                      lane_result(fine[p],k) in ("good","wrong")]
            if failures:
                state="tolerance_disagreement"
        lanes[str(k)]=dict(status=state,last_failure_ps=lo,first_pass_ps=hi)
    comparisons=[]
    for i,j in zip(c.LANES[:2],c.LANES[2:]):
        a,b=lanes[str(i)],lanes[str(j)]
        row=dict(binary=i,skew=j,order="unresolved",exceeds_50ps=False)
        if a["status"]==b["status"]=="resolved":
            lower=a["last_failure_ps"]-b["first_pass_ps"]
            upper=a["first_pass_ps"]-b["last_failure_ps"]
            row.update(binary_minus_skew_ps=[lower,upper],
                       order="skew" if lower>0 else "binary" if upper<0 else "overlap",
                       exceeds_50ps=lower>50 or upper< -50)
        comparisons.append(row)
    return dict(lanes=lanes,pairs=comparisons)


def experiment(corner,acquire):
    history=[]
    data={"base":{},"fine":{}}
    def get(q,points):
        if points:
            require(sorted(set(points))==points,"duplicated or unordered requests")
            history.append([q,points])
            measured=acquire(q,points)
            require(set(measured)==set(points) and not set(measured)&set(data[q]),"wrong response set")
            data[q].update(measured)
    get("base",[GUARD])
    get("base",coarse(corner))
    for _ in range(6):
        probes=midpoint(data["base"])
        if not probes:
            break
        get("base",probes)
    get("fine",refine(data["base"]))
    return dict(schedule=history,observations={tag(q,p):r for q,rows in data.items()
                for p,r in rows.items()},verdict=conclude(data["base"],data["fine"]))


def run(corner,fetch,jobs,patient=False):
    from .journal import Journal
    def filename(q,p):
        return corner+"-"+tag(q,p)
    progress=Journal(("revised-" if patient else "original-")+corner,
            [filename("base",p) for p in [GUARD,*coarse(corner)]],adaptive=True)
    c.verify(fetch)
    original=c.evidence.record("two",fetch)
    design=Circuit(original,ALL)
    require(design.stats["cells"]==458 and design.stats["registers"]==sorted(ALL+SOURCES),
            "feedback closure drift")
    s.OUT.mkdir(parents=True,exist_ok=True)
    records={}
    tools=s.tools()
    print("Registered plan before sweep",digest(PLAN.read_bytes()),corner,design.stats,flush=True)

    def one(q,p):
        with progress.call(filename(q,p)):
            return simulated(q,p)

    def simulated(q,p):
        start=time.monotonic()
        key=tag(q,p)
        deck,columns,meta=c.configuration(design,corner,q,clock=250,period=p,
                                               launch=c.PATIENT if patient else c.FIRST)
        trace,raw=s.simulate(corner+"-"+key,deck,columns,timeout=2400)
        fp=corner+"-"+key+".json"
        blob=formatted(dict(raw,network=meta,physical=False,evidence="reduced_circuit_simulation"))
        (s.OUT/fp).write_bytes(blob)
        r=sample(trace,columns,meta)
        print(key,round(time.monotonic()-start,1),"s",r["qualified"],
              [lane_result(r,lane) for lane in c.LANES],r["control_errors"],r["initial_errors"],
              r["malformed"],flush=True)
        return p,r,fp,digest(blob)

    def group(q,points):
        more=[filename(q,p) for p in points if filename(q,p) not in progress.data["calls"]]
        if more:
            progress.schedule(more)
        result={}
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            for p,r,file,h in pool.map(lambda p:one(q,p),points):
                result[p]=r
                records[file]=h
        return result

    result=experiment(corner,group)
    progress.complete()
    print("Boundary",result["verdict"],flush=True)
    report=dict(schema="sv5-transistor-boundary-1",prior=digest(PLAN.read_bytes()),
                corner=corner,physical=False,approved=False,evidence="reduced_circuit_simulation",
                tools=tools,traces=records,**result)
    if patient:
        report["preparation"]=digest((c.HOME/"preflight.md").read_bytes())
    (s.OUT/(corner+"-boundaries.json")).write_bytes(formatted(report))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("corner",choices=BASE)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--jobs",type=int,default=3,choices=range(1,5))
    p.add_argument("--patient", action="store_true")
    opt=p.parse_args()
    run(opt.corner,opt.fetch,opt.jobs,opt.patient)
