"""Relative lead-grid study on three static views. No receiver, clock or device."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from .model import require, sha
from .reach import archived, CORNERS, plan, STUDY, contrasts, FS_PER_PS

RECORD = STUDY/"relative.json"
FIXED_ERROR = 10
PATH_RADIUS = 25


def normalized(bundle):
    """Shift all modeled leads in the same view by its common nominal control."""
    result = deepcopy(bundle)
    area = result["stages"]["area"]
    for c in CORNERS:
        shift = area["control"][c]
        for row in area["arms"].values():
            row["t"][c] = [t-shift for t in row["t"][c]]
        area["control"][c] = 0
    return result


def checked(bundle,r,e,a):
    """Use the declared worst-case shift. Recheck without normalized coordinates."""
    require(all(type(x) is int and 0<=x<=400 for x in (r,e,a)), "nonnegative integer ps")
    answer = plan(normalized(bundle),CORNERS,r+a,e)
    answer.update(coordinates="relative",anchor_bound_ps=a,model_radius_ps=r)
    if answer["feasible"]:
        grid = answer["grid_ps"]
        stage = bundle["stages"]["area"]
        # Substitute the two extreme anchor translations explicitly, retaining
        # only the path allowance and the independent delivered interval here.
        margin = (r+e)*FS_PER_PS
        n = 0
        for c,key,k,fast,slow in contrasts(bundle,CORNERS):
            for error in (-a,a):
                center = stage["control"][c]
                xs = [center+(v+error)*FS_PER_PS for v in grid]
                require(xs[0]>center+margin and xs[0]<fast-margin
                        and xs[-1]>slow+margin, "absolute bracket conflict")
                require(sum(fast+margin<q<slow-margin for q in xs)>=2, "missing separators")
                n += 1
        answer.update(translated_endpoint_checks=n)
    return answer


def capacity(bundle,r,e):
    """Largest additional integer anchor bound compatible with the whole frame."""
    low,high = -1,401
    while high-low>1:
        mid = (low+high)//2
        if checked(bundle,r,e,mid)["feasible"]:
            low=mid
        else:
            high=mid
    return None if low<0 else low


def report():
    data = archived()
    best = capacity(data,PATH_RADIUS,FIXED_ERROR)
    cases = [0,5,10,15,20,25]
    if best is not None:
        cases = sorted(set(cases+[best,best+1]))
    return dict(schema="sv-relative-sensitivity-1",evidence="asic_model_sensitivity",
                approved_for_testing=False,physical_observations=0,
                reference_plan="383f1a658cf57c306f34561a22132faf115a4755",
                absolute_sha256=sha(STUDY/"resolution.json"),
                gds_sha256=data["stages"]["area"]["gds"],max_anchor_bound_ps=best,
                rows=[checked(data,PATH_RADIUS,FIXED_ERROR,a) for a in cases])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--snapshot",action="store_true")
    mode.add_argument("--query",action="store_true")
    p.add_argument("--radius-ps",type=int,default=PATH_RADIUS)
    p.add_argument("--delivery-ps",type=int,default=FIXED_ERROR)
    p.add_argument("--anchor-ps",type=int,default=0)
    a=p.parse_args()
    if a.query:
        print(json.dumps(checked(archived(),a.radius_ps,a.delivery_ps,a.anchor_ps),
                         indent=2,sort_keys=True))
        return
    info=report()
    raw=(json.dumps(info,sort_keys=True,indent=2)+"\n").encode()
    if a.snapshot:
        with RECORD.open("xb") as out:
            out.write(raw)
    require(RECORD.read_bytes()==raw,"relative record differs")
    print("Largest feasible additional anchor bound (ps):",info["max_anchor_bound_ps"])
    for row in info["rows"]:
        print(row["anchor_bound_ps"],row.get("min_points"),row["grid_ps"] or row["reason"])
    print("Conditional design only. No hardware used or authorized.")


if __name__=="__main__":
    main()
