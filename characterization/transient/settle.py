"""Report every early input level without censoring a failed preflight."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from manufacturing.records import require,formatted,digest
from . import simulator as s,cone as c


def sample(trace,columns,meta):
    first=meta.get("first_ps",c.FIRST)
    v=float(s.VIEWS[meta["corner"]][0])
    checks={}
    for t in [first-400,first+meta["period_ps"]-400]:
        closest=min(trace,key=lambda a:abs(a[0]*1e12-t))
        checks[str(t)]={name:[round(closest[j+1]/v,6),c.level(trace,j+1,v,t)]
                         for j,name in enumerate(columns) if name.endswith(("_D","_Q"))}
    try:
        result=c.result(trace,columns,meta)
    except ValueError as error:
        return dict(status="unqualified",reason=str(error),checks=checks)
    return dict(status="qualified",checks=checks,report=result)


def one(params,panel,counter,delay,tool):
    corner,q,cut,clock,tag,monitor=params
    name=("patient-" if delay>4500 else "extended-" if delay else "original-")+tag
    start=time.monotonic()
    circuit=counter if monitor else panel
    deck,cols,meta=c.configuration(circuit,corner,q,cut,clock,monitor=monitor,
                                 high_guess=tag.endswith("-initial"),launch=c.FIRST+delay)
    print(name,"started",digest(deck.encode()),flush=True)
    trace,raw=s.simulate(name,deck,cols,timeout=2400)
    blob=dict(raw,network=meta,tools=tool,physical=False,approved=False,
              evidence="reduced_circuit_simulation")
    (s.OUT/(name+".json")).write_bytes(formatted(blob))
    observed=sample(trace,cols,meta)
    print(name,round(time.monotonic()-start,1),"seconds",observed["status"],
          observed.get("reason",""),observed.get("report",{}).get("skew_minus_binary_fs"),flush=True)
    return name,dict(observed,raw_sha256=digest(formatted(blob)))


def run(corner,fetch,patient=False):
    c.verify(fetch)
    tools=s.tools()
    source=c.evidence.record("two",fetch)
    require(source[0]["netlist"]==c.replay.frozen()["two"]["net"],"changed source")
    panel,monitor=(c.Circuit(source,b) for b in (c.TARGET,c.MONITOR))
    s.OUT.mkdir(parents=True,exist_ok=True)
    shifts=[c.PATIENT-c.FIRST] if patient else [0,4500]
    items=[(p,d) for d in shifts for p in c.schedule() if p[0]==corner]
    # Report unresolved preflights explicitly. Solver or transfer failures
    # still abort the execution and cannot become a scored record.
    with ThreadPoolExecutor(max_workers=3) as workers:
        results=dict(workers.map(lambda v:one(v[0],panel,monitor,v[1],tools),items))
    require(len(results)==7*len(shifts),"incomplete condition table")
    study=dict(conditions=results,protocol=digest((c.HOME/"settling.md").read_bytes()),
               device_tested=False,approved=False,corner=corner)
    if patient:
        study["preparation"]=digest((c.HOME/"preflight.md").read_bytes())
    (s.OUT/"assessment.json").write_bytes(formatted(study))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("corner",choices=s.VIEWS)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--patient",action="store_true")
    a=p.parse_args()
    run(a.corner,a.fetch,a.patient)
