"""Evaluate the committed four-row DSP extension, including previously seen cases."""
from pathlib import Path
import argparse
import json

from characterization.library import verify
from manufacturing.records import formatted,digest,require
from . import controls,expand,replay,gates,evidence,archives,stage

LOCK="16f8f13a84a5857488c9737df370c8677623ab716678d340eff7d4bfc6a15c84"
EVALUATION="feedback-replay"


def frozen():
    prior=replay.frozen()["two"]
    require(digest((archives.RECORDS/(expand.SCREEN+".json")).read_bytes())==LOCK,
            "expanded input lock changed")
    rows,receipt=archives.read(expand.SCREEN,["extension.json"])
    plan=rows["extension.json"]
    require(plan["plan"]==digest(expand.PLAN.read_bytes()) and
            plan["prior"]==digest(formatted(prior)) and plan["net"]==prior["net"] and
            plan["gds"]==prior["gds_sha256"] and plan["approved"] is plan["device_tested"] is False,
            "extension binding")
    expand.match(plan,prior)
    return prior,plan,receipt


def cases(prior,plan):
    for name,arm in plan["arms"].items():
        for label in expand.ROWS:
            item=arm["choices"][label]
            if item is None:
                yield name,label,None
                continue
            row=dict(prior["arms"][name],selected=item)
            yield name,label,dict(prior,references=item["references"],arms={name:row})


def tasks(prior,plan):
    """A command is shared only when all side cases and the requested chain agree."""
    queue={}
    ids={}
    for name,label,data in cases(prior,plan):
        if not data:
            continue
        unique={}
        for uid,(path,tcl) in replay.requests(data,multiple=label.startswith("all")).items():
            key=digest(tcl.encode())
            other=queue.setdefault(key,(path,tcl))
            require(tcl==other[1] and other[0]["path"]==path["path"],"ambiguous endpoint")
            unique[uid]=key
        ids[name,label]=unique
    return queue,ids


def trials(prior,plan,base):
    inputs=set()
    for name,label,data in cases(prior,plan):
        if data:
            a,b=data["arms"][name]["selected"]["ab"]
            inputs.add(a+256*b)
    probes=controls.controls_for_words(base,inputs)
    for name,label,data in cases(prior,plan):
        if not data:
            continue
        item=data["arms"][name]["selected"]
        probes[tuple(item["ab"])].extend(item["paths"])
    return dict(prior,arms={}),probes


def results(prior,plan,raw):
    queue,ids=tasks(prior,plan)
    require(set(raw)==set(queue),"missing conditional reports")
    old,receipt=archives.read(replay.EVALUATION,["two-evaluation.json"])
    old=old["two-evaluation.json"]
    result={key:{} for key in prior["arms"]}
    for name,label,data in cases(prior,plan):
        if not data:
            result[name][label]=dict(status="no_common_path",cleared=False)
            continue
        candidate=data["arms"][name]["selected"]
        reports={n:raw[k] for n,k in ids[name,label].items()}
        comparison=replay.interpret(data,reports,multiple=label.startswith("all"))
        summary=comparison["outcomes"][name]
        repeats=0
        for uid,path in comparison["paths"].items():
            if path["script_sha256"]==old["paths"][uid]["script_sha256"]:
                require(path["status"]==old["paths"][uid]["status"] and
                        path.get("required_fs")==old["paths"][uid].get("required_fs"),
                        "changed period on repeated query")
                repeats+=1
        if label=="single_static":
            require(repeats==12 and summary==old["outcomes"][name],"prior outcome changed")
        first=prior["arms"][name]["selected"]
        same=all(candidate[k]==first[k] for k in ("target","ab","winner","launch"))
        result[name][label]=dict(summary,prior_commands=repeats,same_trial=same,
                                  paths=comparison["paths"])
    return result


def compute(sta,fetch,jobs):
    verify()
    prior,plan,receipt=frozen()
    print("Expanded trial receipt before replay",LOCK,flush=True)
    files=evidence.record("two",fetch)
    base=expand.references(files)
    data=archives.raw(receipt,expand.SCREEN,fetch)
    records=archives.RECORDS
    raw=replay.unpack(json.loads(data["audit/recurrence/analysis/control-reports.json"]))
    rows,curve=controls.timing(base,raw)
    report,classes=expand.scan(files,prior,curve)
    require(classes==replay.unpack(json.loads(data["audit/recurrence/analysis/classes.json"])),
            "different placement classes")
    report.update(control_rows=rows,simulation=plan["simulation"])
    require(formatted(report)==formatted(plan),"different optimum")
    empty,probes=trials(prior,plan,base)
    check=gates.simulate(stage.OUT/"follow-gates",files[1],empty,empty,extra=probes)
    queue,ids=tasks(prior,plan)
    print("Distinct commands",len(queue),"across",sum(len(v) for v in ids.values()),"cells",check,flush=True)
    body=replay.run(sta,stage.OUT/"follow-queries",files,queue,jobs)
    out=results(prior,plan,body)
    for arm,rows in out.items():
        print(arm,{k:(v.get("directed_margin_fs"),v["cleared"]) for k,v in rows.items()},flush=True)
    raw=replay.pack(body)
    analysis=dict(schema="sv5-conditional-extension-1",evidence="asic_model",approved=False,
                  physical=False,prior=LOCK,simulation=check,results=out,commands=len(queue),
                  report_sha256=raw["sha256"],cells=sum(len(v) for v in ids.values()))
    target=stage.OUT/"analysis"
    target.mkdir(exist_ok=False,parents=True)
    (target/"followup.json").write_bytes(formatted(analysis))
    (target/"followup-raw.json").write_bytes(formatted(raw))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sta",required=True,type=Path)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--jobs",type=int,default=2,choices=range(1,9))
    a=p.parse_args()
    compute(a.sta.resolve(),a.fetch,a.jobs)
