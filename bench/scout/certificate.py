"""Verify the two independent level-count bounds without running a grid solver."""
from collections import defaultdict
import json
from pathlib import Path

from ..accumulator_demo import cases
from ..model import require, sha
from ..reach import CORNERS

HERE = Path(__file__).resolve().parent


def cover(points, constraints, span, h):
    """Direct sweep in the unknown real offset coordinate.

    A level contributes one unit strictly inside (q-H,q-L). At a simultaneous
    event, remove departures before checking the count and then add arrivals.
    Between events the count is constant. Include both endpoints explicitly.
    """
    require(all(type(q) is int for q in points)
            and all(b-a>=h for a,b in zip(points,points[1:])), "bad spacing")
    checks = 0
    for a,b,k in constraints:
        require(a < b, "empty window")
        events = defaultdict(lambda:[0,0])
        events[-span]
        events[span]
        for p in points:
            events[1000*p-b][1] += 1
            events[1000*p-a][0] += 1
        present = 0
        for z in sorted(events):
            off,on = events[z]
            present -= off
            if -span <= z <= span:
                require(present >= k, "open interval uncovered")
                checks += 1
            present += on
            if -span <= z < span:
                require(present >= k, "offset interval uncovered")
                checks += 1
        require(present == 0, "unmatched events")
    return checks


def bound(trace, constraints, span, h):
    """A sum of valid prefix-count inequalities lower-bounds any design."""
    cursor = None
    value = 0
    for step in trace:
        if step[0] == "need":
            _,i,z = step
            require(type(i) is int and 0<=i<len(constraints) and type(z) is int and abs(z)<=span,
                    "unattainable lower-bound witness")
            a,b,k = constraints[i]
            src = (a+z)//1000
            dst = (b+z-1)//1000
            require(dst > src, "empty demand")
            value += k
        else:
            require(step[0] == "space" and len(step)==2 and type(step[1]) is int,
                    "invalid spacing argument")
            src = step[1]
            dst = src-h
            value -= 1
        require(cursor is None or cursor<=src, "prefix proof jumps backwards")
        cursor = dst
    return value


def verify(record):
    plan,caps,leads = cases()
    require(record["physical_observations"]==0 and record["approved_for_testing"] is False
            and record["evidence"] == "asic_model_sensitivity" and record["gds_sha256"]==plan["gds_sha256"]
            and record["commitment_sha256"]==plan["commitment_sha256"]
            and record["plan_sha256"]==sha(HERE/"plan.md"), "study provenance")
    require([record[k] for k in ("primary_ps","radius_ps","error_ps","control_drift_ps","spacing_ps","jump_ps")]
            == [500,25,10,10,21,31] and [row["half_width_ps"] for row in record["rows"]]==[0,250,500,1000],
            "plan differed")
    checks = chains = 0
    for row in record["rows"]:
        span = 1000*row["half_width_ps"]
        require(row["feasible"] is True and [i["vector"] for i in row["stimuli"]]==[0,1,2],
                "incomplete panel")
        events = [20,20]
        n = 0
        for i, block in enumerate(row["stimuli"]):
            p_need, m_need, latest = [], [], []
            for c in CORNERS:
                early = []
                for arm, spec in plan["arms"].items():
                    if spec["vector"] != i:
                        continue
                    times = leads[c,arm]
                    early.extend(times)
                    latest.extend(times)
                    for x,y in zip(times[:2],times[2:]):
                        require((spec["shorter"]=="direct" and x<y) or
                                (spec["shorter"]=="challenger" and y<x), "predicted direction")
                        m_need.append((min(x,y)+35000,max(x,y)-35000,2))
                p_need.append((caps[c]+35000,min(early)-66000,1))
            pilots, master = (block[k]["grid_ps"] for k in ("pilot","master"))
            checks += cover(pilots,p_need,span,21)
            checks += cover(master,m_need,span,21)
            # The final level cannot cover an interior requirement, so remove
            # it for the lower bound, independently of the solver's cap.
            require(master[-1]*1000 > max(latest)+span+35000, "end not bracketed")
            require(len(master)-1 == bound(block["master"]["lower_bound"],m_need,span,21)
                    and len(pilots) == bound(block["pilot"]["lower_bound"],p_need,span,21),
                    "lower and upper bounds differ")
            chains += 2
            require(set(block["branches"]) == set(map(str,pilots)), "incomplete branches")
            lengths = []
            for p in pilots:
                scores = block["branches"][str(p)]
                require(scores[0] == p+31 and scores[1:] == [x for x in master if x>p+51]
                        and scores[-1] == master[-1], "scoring branch")
                # Given that the FIRST all-pass pilot is p, any earlier one
                # failed. This rules out shifts strictly below prev-C-35 ps.
                j = pilots.index(p)
                for cidx,(a,b,_) in enumerate(p_need):
                    low = -span if not j else max(-span,pilots[j-1]*1000-a)
                    if low <= span:
                        require(p*1000 < b+low, "branch misses initial failure")
                lengths.append(len(scores))
            n += len(pilots)
            require(block["scoring_levels"] == [min(lengths),max(lengths)], "level counts")
            for k,extreme in enumerate((min,max)):
                events[k] += 2*(len(pilots)+extreme(lengths))
        require(row["pilots"]==n and row["total_events"]==events, "event counts")
    return dict(bounds=chains,coverage_tests=checks)


if __name__=="__main__":
    print(verify(json.loads((HERE/"grids.json").read_bytes())))
