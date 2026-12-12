"""Predeclared two-tile comparison using integer femtoseconds.

This is an uncertainty sensitivity analysis of extracted models. No sampling
distribution, equipment resolution, usable operating range or die is assumed.
"""
import argparse
import csv
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path

from .records import HERE, digest, formatted, require

MATRIX = ("plain", "ring", "phase_two", "dual")
CORNERS = ("ff","tt","ss")
RADII = (0,10,25,50,100)
ARMS = {"add_draw":(2,7,3,6), "add_search":(2,7,4,5),
        "fir_draw":(8,13,9,12), "fir_search":(8,13,10,11)}
ROOT = HERE/"comparison"


def fs(ps):
    v=Decimal(str(ps))*1000
    require(v.is_finite() and int(v)==v,"non-femtosecond value")
    return int(v)


def one_corner(data, addresses):
    values=data["paths_ps"]
    captures=[fs(values[f"capture_{i:02}"]["max"]) for i in range(15)]
    require(min(captures)>0, "invalid timing path")
    controls={k:fs(r["max"]) for k,r in values.items()
              if k in ("capture_00","capture_01","capture_14") or not k.startswith("capture_")}
    limit=max(controls.values())
    require(limit==fs(data["control_ps"])==controls[data["limiting"]],"control selection")
    vetoes=[i for i in range(2,14) if captures[i]<=limit]
    require(vetoes==data["possible_veto"],"control veto changed")
    i,j,k,l=addresses
    d=[captures[k]-captures[i],captures[l]-captures[j]]
    reference=data["comparisons"][f"{k}/{l}"]
    require(d==[fs(v) for v in reference["challenger_minus_direct_ps"]] and
            reference["strict_same_order"]==(d[0]*d[1]>0) and
            reference["any_veto"]==bool(set(addresses)&set(vetoes)), "contrast mismatch")
    return dict(gaps_fs=d, control_gap_fs=min(captures[q] for q in addresses)-limit,
                control=data["limiting"], control_fs=limit)


def threshold(corners):
    """Minimum pair/control gap over the complete two-copy, three-corner block."""
    require(set(corners)==set(CORNERS),"incomplete corners")
    gaps=[d for p in corners.values() for d in p["gaps_fs"]]
    margins=[p["control_gap_fs"] for p in corners.values()]
    require(len(gaps)==6,"missing replica")
    orientation="direct" if min(gaps)>0 else "challenger" if max(gaps)<0 else "ambiguous"
    reasons=[]
    if orientation=="ambiguous":
        reasons.append("discordant_or_tied")
    if min(margins)<=0:
        reasons.append("control")
    smallest=min(min(margins),min(map(abs,gaps)))
    return dict(direction=orientation, reasons=reasons,
                # This is an exclusive upper bound. A zero gap cannot resolve.
                radius_limit_ps=0 if reasons else smallest/2000,
                minimum_control_gap_ps=min(margins)/1000, by_corner=corners)


def eligible(contrast,radius_ps):
    require(type(radius_ps) is int and radius_ps>=0,"uncertainty setting")
    if contrast["reasons"]:
        return False
    bound=2*fs(radius_ps)
    return all(min(c["control_gap_fs"],*map(abs,c["gaps_fs"])) > bound
               for c in contrast["by_corner"].values())


def analyze(d):
    require(d["evidence"]=="asic_implementation" and d["physical"] is False and
            d["submission_allowed"] is False and d["transition"]["one_transition"]=="equivalent",
            "invalid domain or missing proof")
    require(d["transition"]["registers"]==d["registers"] and d["registers"] in (392,400),
            "wrong state width")
    require(set(d["timing"])==set(CORNERS),"missing timing corner")
    result={k:d[k] for k in ("tiles","strategy","run","registers","area_um2","signal_route_um",
                              "setup_slack_ns","hold_slack_ns","stdcell_utilization",
                              "gds_sha256","kit_tree","tree","electrical_exceptions","gate_checks")}
    result["modes"]={}
    disqualified=bool(d["electrical_exceptions"])
    for k in ("reg","held","select"):
        count=sum(k in d["timing"][v] for v in CORNERS)
        if count==0:
            continue
        require(count==3,"partial endpoint")
        cases={corner:d["timing"][corner][k] for corner in CORNERS}
        dist={}
        for label,addresses in ARMS.items():
            values={c:one_corner(z,addresses) for c,z in cases.items()}
            dist[label]=threshold(values)
            if disqualified:
                dist[label]["reasons"].append("electrical")
                dist[label]["radius_limit_ps"]=0
        numbers={str(u):sum(eligible(c,u) for c in dist.values()) for u in RADII}
        result["modes"][k]=dict(arms=dist, qualified_counts=numbers,
                                minimum_control_gap_ps=min(c["minimum_control_gap_ps"] for c in dist.values()),
                                controls={c:{p:z[p] for p in ("control_ps","limiting","possible_veto")}
                                          for c,z in cases.items()},
                                lanes={c:[z["paths_ps"][f"capture_{i:02}"]["max"] for i in range(15)]
                                       for c,z in cases.items()})
    return result


def rank(analysis):
    require(all(n in analysis for n in MATRIX),"incomplete 2x2")
    ordering=[]
    scores={}
    for name in MATRIX:
        d=analysis[name]
        require(d["tiles"]=="1x2" and d["strategy"]=="area","not matched")
        if d["electrical_exceptions"]:
            continue
        modes=d["modes"]
        primary=modes["held"]["qualified_counts"]["25"]
        secondary=modes["select"]["qualified_counts"]["25"] if "select" in modes else 0
        margin=modes["held"]["minimum_control_gap_ps"]
        # Physical standard cells, excluding the dedicated fill cells.
        scores[name]=[primary,secondary,margin,-d["logic_cells"]]
    for k in sorted(scores,key=scores.get,reverse=True):
        if not ordering or scores[ordering[-1][0]]!=scores[k]:
            ordering.append([])
        ordering[-1].append(k)
    return ordering


def compile_table(records):
    table={}
    for name,data in records.items():
        require(data["id"]==name,"record identity")
        table[name]=analyze(data)
        table[name]["logic_cells"]=data["logic_cells"]
    return dict(evidence="asic_implementation", scope="post_route_sensitivity", radii_ps=RADII,
                modes=table, ordering=rank(table), authorized_for_submission=False)


def read_table(root):
    raw=(root/"manifest.json").read_bytes()
    require(digest(raw)=="ea7ecd2398adcf9b335e2e14223d090b88609c1120fa5dd84413f5b04bbc8741",
            "archived output set has changed")
    m=json.loads(raw)
    data={}
    for name in m["files"]:
        if name.endswith("/record.json") and name.startswith("audit/experiments/"):
            tag=name.split("/")[2]
            b=(root/(tag+".json")).read_bytes()
            require(digest(b)==m["files"][name], "record digest "+name)
            data[tag]=json.loads(b)
    return data


def csv_table(report):
    rows=[]
    for label,d in report["modes"].items():
        for k,item in d["modes"].items():
            for key,r in item["arms"].items():
                for corner,c in r["by_corner"].items():
                    rows.append(dict(build=label,operation=k,pair=key,corner=corner,
                                     challenger_minus_direct_copy1_fs=c["gaps_fs"][0],
                                     challenger_minus_direct_copy2_fs=c["gaps_fs"][1],
                                     control=c["control"],control_fs=c["control_fs"],
                                     min_control_gap_fs=c["control_gap_fs"],order=r["direction"],
                                     excluded_at_zero="|".join(r["reasons"]),
                                     exclusive_radius_limit_ps=r["radius_limit_ps"],
                                     **{f"pass_{u}ps":int(eligible(r,u)) for u in RADII}))
    out=StringIO()
    w=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return out.getvalue().encode()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true",help="regenerate the derived sensitivity and CSV")
    parser.add_argument("--root",type=Path,default=ROOT)
    args=parser.parse_args()
    report=compile_table(read_table(args.root))
    for f,raw in (("sensitivity.json",formatted(report)),("contrasts.csv",csv_table(report))):
        if args.write:
            (args.root/f).write_bytes(raw)
        require((args.root/f).read_bytes()==raw,"stale "+f)
    print("Screening order",report["ordering"])
    for name,d in report["modes"].items():
        print(name,[(k, list(r["qualified_counts"].values()), r["minimum_control_gap_ps"])
                    for k,r in d["modes"].items()])


if __name__=="__main__":
    main()
