"""Account for the entire frozen panel, including absent and contradicted trials."""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path

from asic.accumulator import devices
from manufacturing.comparison import CORNERS,fs
from manufacturing.records import require,digest,formatted
from . import archives,evidence,replay,select,held,gates,stage

DATA=archives.RECORDS
PINS={"feedback-evaluate.json":"b5c58860962c471718498191dc3c2ea571f541fa14a17e223e06be6b16e1df50",
      "repeat.json":"d370cb5a5f6e2af45014c61dd19ce56facdba60d7075b1a2b63163e2ee9b2f86",
      "endpoints.json":"a5e4014e2bedc3de7fdad6db66072290ada07fd034eb5a861c7bc855bddc5650"}
PRIOR="84d96f8bd830e9201eb9f1e4ead5729576526e31"
WINS=("first","second")
RECIPE={"add_draw":("direct","skew"),"add_search":("direct","select"),
        "fir_draw":("direct","select"),"fir_search":("direct","split")}


def read(name):
    buf=(DATA/name).read_bytes()
    require(digest(buf)==PINS[name],"receipt changed "+name)
    return json.loads(buf)


def period(path,corner):
    """Independently sum the four timing terms, treating skew as an interval."""
    entry=path["timing"][corner]
    require(entry["logic_stages"]==len(path["path"])-1,"chain length")
    result=[]
    for k in (0,1):
        base=sum(fs(entry[p][k]) for p in ("cell_ps","wire_ps","setup_ps"))
        result.append(base+250000-fs(entry["capture_minus_launch_ps"][1-k]))
    require(0<result[0]<=result[1] and result==list(map(fs,entry["period_ps"])),"period equation")
    return result


def directions(delta):
    return "first" if delta>0 else "second" if delta<0 else "tie"


def loss(delta,winner):
    require(winner in (0,1),"unknown decision")
    return max(0,delta if winner else -delta)


def directed(arm,selection,question,data,record):
    """Calculate the SDF, STA and joint margins without the ranking helper."""
    row=record["outcomes"][question]
    if selection is None:
        require(row==dict(status="no_common_path",cleared=False),"missing lost path")
        return None
    require(row["status"]=="exact" and row["declared_winner"]==selection["winner"],"endpoint unresolved")
    deltas=[]
    ctl=[]
    pair=[[],[]]
    ref=[]
    detail=[]
    for c in CORNERS:
        scores=[record["paths"][f"{question}-{c}-{key:02}"] for key in arm["lanes"]]
        require(all(t["status"]=="exact" and t["required_fs"]>0 for t in scores),"missing STA")
        per=[s["required_fs"] for s in scores]
        sdf=[period(p,c) for p in selection["paths"]]
        ceiling=data["references"][c]
        ref.append(min(r[0] for r in sdf)-ceiling)
        ctl.append(min(per)-ceiling)
        for i in range(2):
            gap=per[i+2]-per[i]
            deltas.append(gap)
            lo=sdf[i+2][0]-sdf[i][1]
            hi=sdf[i+2][1]-sdf[i][0]
            pair[0].append(lo)
            pair[1].append(-hi)
            detail.append(dict(directed_first_fs=per[i],directed_second_fs=per[i+2],
                               directed_gap_fs=gap,directed_pick=directions(gap),
                               directed_loss_fs=loss(gap,selection["winner"]),
                               sdf_delta_min_fs=lo,sdf_delta_max_fs=hi,
                               sdf_loss_min_fs=min(loss(x,selection["winner"]) for x in (lo,hi)),
                               sdf_loss_max_fs=max(loss(x,selection["winner"]) for x in (lo,hi))))
    bound=list(map(min,pair))
    winner=selection["winner"]
    sdf_gap=min(min(ref),bound[winner])
    sta_gap=min(deltas) if not winner else -max(deltas)
    sta=min(sta_gap,min(ctl))
    require((min(ref),bound,sdf_gap)==(selection["sdf_control_fs"],selection["sdf_pair_fs"],
            selection["score_fs"]) and row["sdf_margin_fs"]==sdf_gap,"SDF margin")
    require(deltas==row["gaps_fs"] and ctl==row["reference_gaps_fs"] and
            sta==row["directed_margin_fs"] and row["declared_gap_fs"]==sta_gap and
            row["cleared"]==(min(sdf_gap,sta)>50000) and row["nominal"]==(min(sdf_gap,sta)>0),
            "conditional timing decision")
    return dict(detail=detail,static_margin=sdf_gap,sta_margin=sta,sta_gap=sta_gap,
                joint=min(sta,sdf_gap))


def report(label,data,prior,ev,endpoints):
    require(ev["prior"]==replay.LOCK and ev["selected"]==digest(formatted(data))
            and ev["device_tested"] is ev["approved"] is False and
            ev["label"]==label and ev["evidence"]=="asic_model","unbound outcome")
    code,checks=gates.build(data,prior)
    sim=ev["simulation"]
    require(sim["netlist"]==data["net"] and sim["device_tested"] is False and
            sim["testbench"]==digest(code.encode()) and set(sim["mutations"])=={"bad_data","extra_pulse"}
            and all(sim[k]==v for k,v in checks.items()),"incomplete gate checks")
    pairs=replay.requests(data)
    require(set(pairs)==set(ev["paths"]) and all(
        digest(q[1].encode())==ev["paths"][k]["script_sha256"] for k,q in pairs.items()),
        "STA command changed")
    summaries={}
    for c in CORNERS:
        s=endpoints[c]
        require(s["ceiling"]==data["references"][c] and s["lib"]==ev["libraries"][c]
                and s["min_hold"]>0 and s["ceiling"]==max(v for k,v in s["bank"].items()
                                                          if k in ("0","1","14","15")),
                "reference or hold")
        summaries[c]=dict(bank_fs=s["bank"],ceiling_fs=s["ceiling"])
    require(data["held"]==select.aggregate(summaries,data["panel"]),"wrong bank analysis")
    allrows=[]
    arms=[]
    for name,arm in data["arms"].items():
        trial=arm["selected"]
        base=data["held"][name]
        roll=directed(arm,trial,name,data,ev)
        pick=stage.forecast()["choices"][name] if label=="two" else None
        methods=pick["methods"] if pick else RECIPE[name]
        rows=[]
        for j,value in enumerate(base["gaps_fs"]):
            c=CORNERS[j//2]
            idx=j%2
            a,b=[endpoints[c]["bank"][str(arm["lanes"][k])] for k in (idx,idx+2)]
            require(value==b-a,"sign")
            cell=dict(layout=label,comparison=name,corner=c,copy=idx+1,first=methods[0],
                      second=methods[1],held_first_fs=a,held_second_fs=b,held_gap_fs=b-a,
                      held_pick=directions(b-a),reference_fs=data["references"][c])
            if roll:
                cell.update(roll["detail"][j])
            if pick:
                for source,field in (("isolated_fpga","fpga_ps"),("isolated_asic","isolated_fs")):
                    p,q=pick[field]
                    require(p!=q,"prior tie")
                    decision=int(q<p)
                    cell[source+"_pick"]=WINS[decision]
                    cell[source+"_held_loss_fs"]=loss(b-a,decision)
                    if roll:
                        cell[source+"_directed_loss_fs"]=loss(cell["directed_gap_fs"],decision)
            rows.append(cell)
        counts={key:sum(q[key] for q in arm["counts"])
                for key in ("changed","stable","classes","pair_only","joint")}
        summary=dict(layout=label,comparison=name,methods=list(methods),counts=counts,
                     held=base["radius25"]["joint"],held_nominal=base["zero"]["joint"],
                     held_pair=base["radius25"]["pair"],held_ties=base["gaps_fs"].count(0),
                     selected=None,cleared=False)
        if roll:
            result=ev["outcomes"][name]
            summary.update(selected={k:trial[k] for k in ("ab","states","target","winner","launch")},
                joint_fs=roll["joint"],sdf_fs=roll["static_margin"],directed_fs=roll["sta_margin"],
                directional_fs=roll["sta_gap"],control_fs=min(result["reference_gaps_fs"]),
                sdf_control_fs=trial["sdf_control_fs"],sdf_directional_fs=trial["sdf_pair_fs"][trial["winner"]],
                cleared=roll["joint"]>50000,directed_pick=result["radius25"]["joint"],
                directed_ties=result["gaps_fs"].count(0),radius_limit_fs=max(0,roll["joint"])/2)
        allrows.extend(rows)
        arms.append(summary)
    return arms,allrows


def derive():
    designs=replay.frozen()
    names=[k+"-evaluation.json" for k in designs]
    data,receipt=archives.read(replay.EVALUATION,names)
    require(read("feedback-evaluate.json")==receipt and receipt["manifest"]["head_sha"]==PRIOR,
            "wrong conditional run")
    repeated=read("repeat.json")
    require(repeated["exact_files"]==80 and repeated["total_files"]==96 and
            repeated["builds"][0]["gds_sha256"]==designs["two"]["gds_sha256"] and
            repeated["powered_devices"]==0 and not repeated["submitted"],"repeat")
    endpoints=read("endpoints.json")
    arms=[]
    rows=[]
    totals=Counter()
    for label,design in designs.items():
        original=designs["two" if label=="two" else "area"]
        record=data[label+"-evaluation.json"]
        a,b=report(label,design,original,record,endpoints[label])
        arms.extend(a)
        rows.extend(b)
        totals.update({k:record["simulation"][k] for k in ("trials","bus_reads","internal_pin_checks")})
        totals.update(directed_paths=len(record["paths"]))
    require(len(arms)==23 and len(rows)==138 and sum("joint_fs" in r for r in arms)==20
            and totals==dict(directed_paths=240,trials=94,bus_reads=4512,internal_pin_checks=9796),
            "panel size")
    totals.update(no_common_path=sum(r["selected"] is None for r in arms),
                  jointly_resolved=sum(r["cleared"] for r in arms))
    counts={}
    for t in (0,10000,25000,50000,100000):
        counts[str(t)]={k:sum(s.get(k,-1)>2*t for s in arms) for k in
                      ("sdf_directional_fs","sdf_fs","directional_fs","directed_fs","joint_fs")}
    result=dict(schema="sv5-assessment-1",evidence="asic_model",physical=False,approved=False,
                totals=dict(totals),by_radius_fs=counts,comparisons=arms)
    header=list(dict.fromkeys(k for r in rows for k in r))
    csv_text=io.StringIO()
    writer=csv.DictWriter(csv_text,fieldnames=header,lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return result,csv_text.getvalue().encode()


def deep(fetch):
    first=archives.raw(json.loads((DATA/"feedback-screen.json").read_bytes()),replay.SCREEN,fetch)
    second=archives.raw(read("feedback-evaluate.json"),replay.EVALUATION,fetch)
    require(formatted(evidence.repeat("two",fetch))==(DATA/"repeat.json").read_bytes(),"repeat changed")
    designs=replay.frozen()
    endpoints=read("endpoints.json")
    from characterization.library import verify
    verify(fetch)
    for k,d in designs.items():
        original=designs["two" if k=="two" else "area"]
        f=evidence.record(k,fetch and k!="two")
        prefix="audit/recurrence/analysis/"+k+"-"
        views=replay.unpack(json.loads(first[prefix+"held.json"]))
        prior=None if k in ("area","two") else select.selections(original)
        fresh=select.selection(k,f,views,prior)
        require(formatted(fresh)==formatted(d),"replayed selection")
        for c,s in views.items():
            detail=s["summary"]
            require(endpoints[k][c]==dict(ceiling=detail["ceiling_fs"],bank=detail["bank_fs"],
                    lib=s["library"],min_hold=min(r["slack_fs"] for r in
                    detail["all_registers"]["reg_min"].values())),"bank summary")
        ev=json.loads(second[prefix+"evaluation.json"])
        found=replay.index(f,d,original)
        catalog=json.loads(second[prefix+"catalog.json"])
        raw=json.loads(second[prefix+"reports.json"])
        require(formatted(found)==formatted(replay.unpack(catalog))
                and ev["catalog_sha256"]==catalog["sha256"] and ev["reports_sha256"]==raw["sha256"],
                "membership archive")
        checked=replay.interpret(d,replay.unpack(raw))
        require(all(formatted(ev[q])==formatted(r) for q,r in checked.items()),"STA path drift")
        print("Reconstructed",k,len(checked["paths"]),"directed reports",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw",action="store_true")
    parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--write",action="store_true")
    a=parser.parse_args()
    devices.audit("two")
    summary,table=derive()
    for name,blob in [("analysis.json",formatted(summary)),("contrasts.csv",table)]:
        if a.write:
            with (DATA/name).open("xb") as out:
                out.write(blob)
        require((DATA/name).read_bytes()==blob,"stale report "+name)
    print(summary["totals"],summary["by_radius_fs"])
    if a.raw or a.fetch:
        deep(a.fetch)
