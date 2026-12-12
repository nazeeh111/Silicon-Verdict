"""Robust control-only pilots and fresh scoring sweeps on an integer-ps lattice.

Input paths are reported in integer fs. The unknown offset can take every real
value in the specified interval. This is scenario analysis with no device I/O.
"""
import argparse
from bisect import bisect_right
from collections import defaultdict, deque
import json
from pathlib import Path

from ..accumulator_demo import cases
from ..model import require, sha
from ..reach import CORNERS, above, below, check_intervals, minimum

HERE = Path(__file__).resolve().parent
FILE = HERE / "grids.json"
FS = 1000
R, E, DRIFT = 25, 10, 10
H = 2*E + 1
J = H + DRIFT
PRIMARY = 500
SENSITIVITY = (0, 250, PRIMARY, 1000)


def windows(data, i):
    """(open interval in fs at zero shift, quota) and the last target."""
    panel, limits, lead = data
    pilots, master, endpoint = [], [], []
    pairs = []
    margin = (R+E)*FS
    for corner in CORNERS:
        early = []
        for arm, spec in panel["arms"].items():
            if spec["vector"] != i:
                continue
            ts = lead[corner, arm]
            for j in (0,1):
                a,b = ts[j], ts[j+2]
                fast,slow = (a,b) if spec["shorter"] == "direct" else (b,a)
                pairs.append((corner,arm,j,fast,slow))
                early.append(fast)
                endpoint.append(slow)
                master.append((fast+margin,slow-margin,2))
        pilots.append((limits[corner]+margin, min(early)-margin-J*FS, 1))
    return pilots, master, max(endpoint)+margin, pairs


def blocks(windows, span):
    """Integer constraints sufficient for all real offsets in [-span, span].

    Between consecutive loss-of-coverage events the lower integer level stays
    fixed and only the upper one can increase. Represent each constraint by an
    actual interval index and a real shift expressed in integer fs.
    """
    table = {}
    for i, (a,b,k) in enumerate(windows):
        def add(z):
            key = (above(a+z), below(b+z), k)
            table.setdefault(key, (i,z))
        add(-span)
        for left in range((a-span)//FS+1, (a+span)//FS+1):
            add(left*FS-a)
    # A contained window of the same demand implies the wider one.
    keep = {}
    tight = {}
    for a,b,k in sorted(table, key=lambda p: (-p[0],p[1])):
        if k not in tight or b < tight[k]:
            keep[a,b,k] = table[a,b,k]
            tight[k] = b
    return keep


def dual(grid, spacing, conditions):
    """Extract a tight counting proof with monotonic steps left implicit."""
    lo = min(a for a,_,_ in conditions)
    hi = max(b for _,b,_ in conditions)
    demand = defaultdict(list)
    for (a,b,k),(window,z) in conditions.items():
        demand[a-1].append((b,k,["need",window,z]))
    before = {lo-1: None}
    queue = deque(before)

    def visit(src,dst,n,step):
        if dst not in before and bisect_right(grid,dst) == bisect_right(grid,src)+n:
            before[dst] = src,step
            queue.append(dst)
    while queue:
        p = queue.popleft()
        if p == hi:
            break
        visit(p,p+1,0,None)
        if p-spacing >= lo-1:
            visit(p,p-spacing,-1,["space",p])
        for dst,k,reason in demand[p]:
            visit(p,dst,k,reason)
    require(hi in before, "no tight path for claimed minimum")
    path = []
    while hi != lo-1:
        hi,step = before[hi]
        if step:
            path.append(step)
    return path[::-1]


def solve(requirements, span, spacing):
    cond = blocks(requirements, span)
    lo = min(a for a,_,_ in cond)
    hi = max(b for _,b,_ in cond)
    grid = minimum(lo,hi,spacing,cond)
    if not grid:
        return None
    witness = dual(grid,spacing,cond)
    return dict(grid_ps=grid,lower_bound=witness)


def score_grid(p, master):
    first = p+J
    return [first] + [q for q in master if q >= first+H]


def build(data, vector, span_ps):
    """Check frozen order at extremes and include every possible pilot branch."""
    p_need, m_need, last, pairs = windows(data,vector)
    span = span_ps*FS
    pilot = solve(p_need,span,H)
    main = solve(m_need,span,H)
    if not pilot or not main:
        return dict(vector=vector,feasible=False,pilot=pilot,master=main)
    master = main["grid_ps"]
    # Any possible interior point precedes the compulsory final passing level.
    master.append(max(above(last+span),master[-1]+H))
    branches = {str(p):score_grid(p,master) for p in pilot["grid_ps"]}
    tests = 0
    for k,c in enumerate(CORNERS):
        for z in sorted(set([-span,0,span])):
            # Any earlier control pass can only add scoring levels.
            first = next(p for p in pilot["grid_ps"] if p*FS>p_need[k][0]+z)
            require(first*FS < p_need[k][1]+z, "cannot bracket after pilot")
            for p in pilot["grid_ps"]:
                if p > first:
                    break
                tests += check_intervals(branches[str(p)],
                    [(c,arm,copy,a+z,b+z) for v,arm,copy,a,b in pairs if v==c],R,E)
    sizes = [len(row) for row in branches.values()]
    return dict(vector=vector, feasible=True, pilot=pilot, master=main, branches=branches,
                extreme_bracket_checks=tests, scoring_levels=[min(sizes),max(sizes)])


def report():
    data = cases()
    rows = []
    for d in SENSITIVITY:
        panel = [build(data,i,d) for i in range(len(data[0]["vectors"]))]
        case = dict(half_width_ps=d,stimuli=panel,feasible=all(r["feasible"] for r in panel))
        if case["feasible"]:
            pilots = sum(len(row["pilot"]["grid_ps"]) for row in panel)
            # Two repeats, old/new guards on each side of scoring per vector,
            # and two references per input polarity around each of two phases.
            case["pilots"] = pilots
            case["total_events"] = [2*(pilots+sum(row["scoring_levels"][k] for row in panel))
                                    + 4*len(panel) + 8 for k in (0,1)]
        rows.append(case)
    return dict(schema="sv-control-pilot-v1",evidence="asic_model_sensitivity",
                physical_observations=0,approved_for_testing=False,
                plan_sha256=sha(HERE/"plan.md"),gds_sha256=data[0]["gds_sha256"],
                commitment_sha256=data[0]["commitment_sha256"],primary_ps=PRIMARY,
                radius_ps=R,error_ps=E,control_drift_ps=DRIFT,spacing_ps=H,jump_ps=J,rows=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--record",action="store_true")
    args = p.parse_args()
    result = report()
    raw = (json.dumps(result,indent=2,sort_keys=True)+"\n").encode()
    if args.record:
        with FILE.open("xb") as f:
            f.write(raw)
    require(FILE.read_bytes()==raw, "changed pilot result")
    for row in result["rows"]:
        print(row["half_width_ps"],"ps", row.get("total_events","infeasible"),
              [(len(v["pilot"]["grid_ps"]),len(v["master"]["grid_ps"]),v["scoring_levels"])
               for v in row["stimuli"] if v["feasible"]])


if __name__ == "__main__":
    main()
