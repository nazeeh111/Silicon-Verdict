"""Find minimum integer-ps grids under a sufficient lead-resolution criterion.

Every input is a modeled threshold. This module emits no lab settings, hardware
instructions or evidence of attainable precision. The model radius and delivered
offset bound are deterministic stress assumptions, never measured error bars.
"""
import argparse
from itertools import product
import json
from pathlib import Path

from . import phase, toggle
from .model import require, sha
from characterization.toggle.export import data as archived

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT/"characterization/toggle"
RECORD = STUDY/"resolution.json"
CORNERS = ("ff","tt","ss")
FS_PER_PS = 1000


def minimum(lo, hi, spacing, requirements):
    """Minimum points separated by at least spacing. Inclusive integer windows.

    P[j] counts selected points among the first j sites starting at lo. Every
    constraint is a lower bound P[v] >= P[u]+k. P[0] stays zero. A fixed
    point attains the path lower bounds. No feasibility tolerance is used.
    """
    require(type(spacing) is int and spacing > 0, "spacing must be positive")
    if lo > hi:
        return None
    n = hi-lo+1
    req = []
    for a,b,k in requirements:
        require(type(k) is int and k >= 1, "invalid quota")
        a,b = max(a,lo),min(b,hi)
        if b-a < spacing*(k-1):
            return None
        req.append((a-lo,b-lo+1,k))
    # Synchronous Bellman-Ford would also work. Sweeps along the two chains
    # accelerate propagation. There are n+1 vertices, all reachable from 0.
    p = [0]*(n+1)
    for _ in range(n+1):
        prev = p.copy()
        for a,b,k in req:
            p[b] = max(p[b], p[a]+k)
        for j in range(1,n+1):
            if p[j]<p[j-1]:
                p[j] = p[j-1]
        for j in range(n,0,-1):
            i = max(0,j-spacing)
            if p[i]<p[j]-1:
                p[i] = p[j]-1
        if p[0]:
            return None
        if p == prev:
            selected = [lo+j-1 for j in range(1,n+1) if p[j]>p[j-1]]
            require(len(selected)==p[-1]
                    and all(y-x>=spacing for x,y in zip(selected,selected[1:]))
                    and all(sum(a<=x<=b for x in selected)>=k for a,b,k in requirements),
                    "prefix count verification")
            return selected
    return None


def above(fs):
    return fs // FS_PER_PS + 1


def below(fs):
    return (fs-1) // FS_PER_PS


def contrasts(bundle, corners):
    """Read conditional leads in fs, ordering the two banks by their locked prediction."""
    stage = bundle["stages"]["area"]
    for c in corners:
        for key,arm in stage["arms"].items():
            times = arm["t"][c]
            for k in (0,1):
                a,b = times[k],times[k+2]
                f,s = (a,b) if bundle["arms"][key]["predicted_faster"]=="direct" else (b,a)
                yield c,key,k,f,s


def check_intervals(grid, cases, radius_ps, delivery_ps):
    """Corner extremes with the actual interval reducer. Synthetic, never a lab run."""
    levels = [(q-delivery_ps,q+delivery_ps) for q in grid]
    bounds = 0
    for c,key,replica,f,s in cases:
        # Maximize the fast upper bracket and minimize the slow lower bracket
        # separately. This is stricter than forcing common realization errors.
        for fast,slow in product((f-radius_ps*1000,f+radius_ps*1000),
                                 (s-radius_ps*1000,s+radius_ps*1000)):
            groups = [[(lo,hi,{i for i,t in enumerate((fast,slow)) if d*1000<=t})
                       for d in (lo,hi)] for lo,hi in levels]
            a,b = (phase._bracket(groups,i) for i in (0,1))
            require(toggle.classify(a,b)=="direct",
                    f"interval replay drift on {c} {key} copy {replica}")
            bounds += 1
    return bounds


def plan(bundle, corners, radius_ps, delivery_ps, *, replay=True):
    """An engineering sensitivity test on a 1 ps integer lattice."""
    require(len(set(corners))==len(corners)>0 and set(corners)<=set(CORNERS), "corner set")
    require(all(type(i) is int and 0<=i<=1000 for i in (radius_ps,delivery_ps)),
            "use nonnegative integer ps up to 1000")
    stage = bundle["stages"]["area"]
    require(stage["gds"]==toggle.source()["gds_sha256"],"wrong layout")
    cases = list(contrasts(bundle,corners))
    front = max(stage["control"][c] for c in corners)
    first = min(t for *_,a,b in cases for t in (a,b))
    last = max(t for *_,a,b in cases for t in (a,b))
    r = (radius_ps+delivery_ps)*FS_PER_PS
    lo = above(front+r)
    first_max = below(first-r)
    spacing = 2*delivery_ps+1
    last_min = above(last+r)
    # A grid with delivery headroom may always end at last_min+spacing.
    # All internal windows end earlier than last_min.
    hi = last_min+spacing
    res = dict(corners=list(corners),radius_ps=radius_ps,delivery_ps=delivery_ps,
               control_ceiling_fs=front,first_target_fs=first,last_target_fs=last,
               min_first_ps=lo,max_first_ps=first_max,min_spacing_ps=spacing,
               feasible=False,grid_ps=None)
    if first_max<lo:
        return dict(res,reason="control_and_first_failure_conflict")
    constraints = [(lo,first_max,1),(last_min,hi,1)]
    for c,arm,k,f,s in cases:
        a,b = above(f+r),below(s-r)
        if b-a<spacing:
            return dict(res,reason="two_separating_levels_do_not_fit",witness=dict(
                corner=c,arm=arm,copy=k,first_ps=a,last_ps=b))
        constraints.append((a,b,2))
    selected = minimum(lo,hi,spacing,constraints)
    if selected is None:
        return dict(res,reason="incompatible_spacing_between_windows")
    checks = check_intervals(selected,cases,radius_ps,delivery_ps) if replay else 0
    return dict(res,feasible=True,reason="sufficient_screen",grid_ps=selected,
                min_points=len(selected),sample_events_two_repeats=8*len(selected),
                simulated_extreme_pairs=checks)


def capacity(bundle,corners,radius_ps):
    """Increasing delivery bounds only tightens the requirements."""
    good,bad=-1,1001
    while bad-good>1:
        e=(good+bad)//2
        if plan(bundle,corners,radius_ps,e,replay=False)["feasible"]:
            good=e
        else:
            bad=e
    return None if good<0 else good


def report():
    bundle=archived()
    rows=[]
    for names in [(c,) for c in CORNERS]+[CORNERS]:
        for radius in (0,10,25,50,100):
            cap=capacity(bundle,names,radius)
            row=dict(corners=list(names),radius_ps=radius,max_integer_delivery_ps=cap,
                     proposed=plan(bundle,names,radius,10))
            if cap is not None:
                row["limit"]=plan(bundle,names,radius,cap)
                row["beyond"]=plan(bundle,names,radius,cap+1)
            rows.append(row)
    return dict(schema="sv-probe-grid-1", evidence="asic_model_sensitivity",
                approved_for_testing=False, physical_observations=0,
                gds_sha256=bundle["stages"]["area"]["gds"],
                inputs={f:sha(STUDY/f) for f in ("lock.json","area/selection.json","area/paths.json")},
                rows=rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--snapshot",action="store_true")
    p.add_argument("--query",choices=(*CORNERS,"all"))
    p.add_argument("--radius-ps",type=int,default=25)
    p.add_argument("--delivery-ps",type=int,default=10)
    a=p.parse_args()
    if a.query:
        require(not a.snapshot,"cannot snapshot a custom query")
        row=plan(archived(),CORNERS if a.query=="all" else (a.query,),a.radius_ps,a.delivery_ps)
        print(json.dumps(row,indent=2,sort_keys=True))
        return
    info=report()
    data=(json.dumps(info,sort_keys=True,indent=2)+"\n").encode()
    if a.snapshot:
        with RECORD.open("xb") as out:
            out.write(data)
    require(data==RECORD.read_bytes(),"resolution record differs")
    for row in info["rows"]:
        if row["radius_ps"]==25:
            print(row["corners"],"max delivery ps",row["max_integer_delivery_ps"],
                  "at 10 ps",row["proposed"]["grid_ps"] or row["proposed"]["reason"])
    print("Model sensitivity only. No hardware command was generated.")


if __name__=="__main__":
    main()
