"""Create and replay pre-conditional timing choices, without measuring devices."""
import argparse
import json
from pathlib import Path

from asic.accumulator.study import pack, unpack
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.records import digest, formatted, require
from . import held
from .paths import PANELS,frame,edge_key
from .stage import BASE, OUT
from .evidence import record, HISTORY, DESIGNS
from .proof import prove

DATA=BASE/"records"


def classifier(gaps,clearance,radius=25000):
    require(len(gaps)==6 and type(radius) is int and radius>=0, "comparison panel")
    bound=radius*2
    result="unresolved"
    if min(gaps)>bound:
        result="first"
    elif max(gaps)<-bound:
        result="second"
    elif min(gaps)<0<max(gaps):
        result="conflicting"
    return dict(pair=result,control_pass=clearance>bound,
                joint=result if result in ("first","second") and clearance>bound else "unresolved")


def aggregate(summary,panel):
    table={}
    for key,ids in PANELS[panel][0].items():
        delta=[]
        controls=[]
        for c in CORNERS:
            s=summary[c]
            a,b,x,y=[s["bank_fs"][str(i)] for i in ids]
            delta.extend([x-a,y-b])
            controls.append(min(a,b,x,y)-s["ceiling_fs"])
        table[key]=dict(gaps_fs=delta,reference_gaps_fs=controls,
                        zero=classifier(delta,min(controls),0),radius25=classifier(delta,min(controls)))
    return table


def selection(label,files,reports,prior=None):
    meta,net=files[:2]
    panel="legacy" if label in HISTORY else "dsp"
    require(meta["stage"]==label and meta["electrically_eligible"] and not meta["physical"]
            and not meta["approved_for_submission"],"layout unavailable")
    views={}
    for c in CORNERS:
        body=reports[c]
        require(digest(held.library(c).read_bytes())==body["library"],"different library")
        check=held.inspect(net,body["reports"])
        require(body["summary"]==check,"STA replay drift")
        views[c]=check
    ctrl={c:s["ceiling_fs"] for c,s in views.items()}
    study=frame(files,panel,ctrl,prior)
    study.update(held=aggregate(views,panel),sdc_sha256=meta["sdc_sha256"],net=meta["netlist"],
                 sdf_sha256=meta["sdf_sha256"],spef_sha256=meta["spef_sha256"],
                 study_sha256=digest((BASE/"plan.md").read_bytes()),approved_for_testing=False)
    return study


def selections(study):
    return {k:v["selected"] for k,v in study["arms"].items()}


def canonical(obj):
    return json.loads(formatted(obj))


def data_record(key,files,reports,prior=None):
    data=selection(key,files,reports,prior)
    print(key,"reference ceilings",data["references"],flush=True)
    for k,v in data["arms"].items():
        p=v["selected"]
        print(k,[sum(q[j] for q in v["counts"]) for j in ("changed","stable","classes","pair_only","joint")],
              "choice",None if p is None else (p["ab"],p["target"],p["winner"],p["score_fs"]),
              "aggregate",data["held"][k]["radius25"],flush=True)
    return data


def check_paths(panel,chosen):
    arms,coef=PANELS[panel]
    require(set(chosen)==set(arms),"missing comparison")
    for k,entry in chosen.items():
        counts=entry["counts"]
        require(list(v["bit"] for v in counts)==list(range(8))
                and entry["lanes"]==list(arms[k]) and entry["coefficients"]==list(coef[arms[k][0]]),
                "panel structure")
        for count in counts:
            require(0<=count["joint"]<=count["pair_only"]<=count["stable"]<=count["changed"]<=2048,
                    "unsupported stimulus")
        if entry["classes"]:
            opts=[]
            for bit in range(8):
                rows=[q for q in entry["classes"] if q[0]==bit]
                require(len(rows)==counts[bit]["classes"] and
                        sum(r[2] for r in rows)==counts[bit]["stable"] and
                        sum(r[2] for r in rows if max(r[4:6])>50000)==counts[bit]["pair_only"] and
                        sum(r[2] for r in rows if min(r[3],max(r[4:6]))>50000)==counts[bit]["joint"],
                        "class total")
                for _,word,n,ctrl,g0,g1,mask in rows:
                    for j,g in enumerate((g0,g1)):
                        opts.append(dict(winner=j,ab=[word%256,word//256],score_fs=min(g,ctrl),
                                         target=bit,members=n,mask_sha256=mask))
            best=min(opts,key=edge_key)
            require(all(entry["selected"][field]==v for field,v in best.items()), "changed optimum")


def compute(sta,fetch):
    verify()
    output=OUT/"analysis"
    output.mkdir(parents=True,exist_ok=False)
    from asic.accumulator import proof as verifier
    from .stage import stage
    route=stage("two")
    mapping=verifier.mapping(route,checker=prove)
    (output/"map-proof.json").write_bytes(formatted(mapping))
    print("Mapped all-state proof and five mutations verified",flush=True)
    options={}
    for key in DESIGNS:
        files=record(key,fetch)
        views=held.run(sta,files,OUT/"timing"/key)
        old=None if key in ("area","two") else selections(options["area"])
        options[key]=data_record(key,files,views,old)
        check_paths(options[key]["panel"],canonical(options[key]["arms"]))
        snapshot=pack(views)
        require(unpack(snapshot)==views,"timing archive encoding")
        (output/(key+"-held.json")).write_bytes(formatted(snapshot))
        (output/(key+"-selection.json")).write_bytes(formatted(options[key]))
        if key=="two":
            proofs=prove(files[1].decode(),OUT/"post-route-proof")
            require(proofs["net"]==options[key]["net"],"different routed model")
            (output/"proof.json").write_bytes(formatted(proofs))
    print("HELD_AND_SDF_COMPLETE. No directed STA selection has been scored.")


def replay(folder,fetch=False):
    verify()
    options={}
    for key in DESIGNS:
        files=record(key,fetch)
        views=unpack(json.loads((folder/(key+"-held.json")).read_bytes()))
        old=None if key in ("area","two") else selections(options["area"])
        options[key]=data_record(key,files,views,old)
        require(formatted(options[key])==(folder/(key+"-selection.json")).read_bytes(),
                "different transition set "+key)
        check_paths(options[key]["panel"],canonical(options[key]["arms"]))
    return options


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--sta",type=Path)
    p.add_argument("--reports",type=Path)
    a=p.parse_args()
    if a.sta:
        compute(a.sta.resolve(),a.fetch)
    else:
        require(a.reports is not None,"give --reports or --sta")
        replay(a.reports,a.fetch)
