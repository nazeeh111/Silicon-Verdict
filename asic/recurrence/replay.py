"""Conditional STA on the public SV5 choices. No oracle changes or on-device I/O."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import subprocess

from asic.accumulator import timing
from asic.accumulator.study import pack,unpack
from asic.accumulator.proof import FAULTS
from characterization.library import verify
from characterization.paired.replay import evaluate,reference
from manufacturing.comparison import CORNERS
from manufacturing.records import digest,formatted,require
from . import archives, gates, paths, select, stage
from .evidence import record,DESIGNS,HISTORY

# Filled from the receipt's exact public bytes before any conditional query.
LOCK="bf34c636e691702976728961b1704a4627ef68b09d489ca059f28085f8f65d20"
SCREEN="feedback-screen"
EVALUATION="feedback-evaluate"
SELECTIONS=[k+"-selection.json" for k in DESIGNS]+["map-proof.json","proof.json"]


def frozen():
    require(digest((archives.RECORDS/(SCREEN+".json")).read_bytes())==LOCK,
            "invalid prior receipt, refusing to evaluate")
    reports,_=archives.read(SCREEN,SELECTIONS)
    designs={k:reports[k+"-selection.json"] for k in DESIGNS}
    require(formatted(stage.forecast())==(stage.BASE/"forecast.json").read_bytes(),
            "source forecast")
    wanted={f"check_{i}":"proved" for i in range(16)}
    wanted.update(joint="proved")
    wanted.update({"corrupt_"+k:"counterexample" for k in FAULTS})
    for r in [reports["map-proof.json"],reports["proof.json"]]:
        require(r["arbitrary_state_bits"]==124 and r["property"]==wanted
                and r["physical"] is False,"formal proof and negative controls")
    require(reports["proof.json"]["net"]==designs["two"]["net"]
            and reports["map-proof.json"]["source"]==digest(stage.rtl().encode()),"proof binding")
    for label,data in designs.items():
        require(data["schema"]=="sv5-interval-screen-1" and
                data["study_sha256"]==digest((stage.BASE/"plan.md").read_bytes()) and
                data["panel"]==("legacy" if label in HISTORY else "dsp") and
                data["device_tested"] is data["approved_for_testing"] is False,
                "study version or evidence mismatch")
        select.check_paths(data["panel"], data["arms"])
        original=designs["area" if label in HISTORY else "two"]
        for k,arm in data["arms"].items():
            prior=original["arms"][k]["selected"]
            entry=arm["selected"]
            if entry is not None:
                require(prior and all(prior[q]==entry[q] for q in
                        ("target","ab","winner","states","launch")),"different carried trial")
    return designs


def command(path,corner):
    """One process per condition. The changing startpoint is a register Q."""
    require(corner in CORNERS,"unregistered view")
    lines=["read_liberty ../"+corner+".lib","read_verilog ../chip.v",
           "link_design "+stage.TOP,"read_sdc ../chip.sdc","read_spef ../chip.spef",
           *timing.assumptions()]
    for pin,v in sorted(path["case"].items()):
        reference(pin)
        require(type(v) is int and v in (0,1),"invalid settled value")
        lines.extend(["set p [get_pins {"+pin+"}]",
                      'if {[llength $p] != 1} { error "ambiguous case input" }',
                      f"set_case_analysis {v} $p"])
    chain=path["path"]
    for _,edge,p,q in chain:
        reference(p)
        reference(q)
        require(type(edge) is int and edge in (0,1),"unknown edge")
    start,finish=chain[0],chain[-1]
    require(start[2].endswith("/Q") and start[2]==path["launch_q"] and
            finish[3].endswith("/D") and finish[3]==path["capture_d"],"clocked endpoints")
    origin="-from [all_registers -clock_pins] "
    origin+=("-rise_through " if not start[1] else "-fall_through ")+"[get_pins {"+start[2]+"}]"
    sink=("-rise_to " if not finish[1] else "-fall_to ")+"[get_pins {"+finish[3]+"}]"
    lines.extend(["report_checks -path_delay max "+origin+" "+sink+
              " -digits 8 -group_path_count 1 -endpoint_path_count 1 -format json > result.json",
              'puts "END_PROBE"'])
    return "\n".join(lines)+"\n"


def requests(data,*,multiple=False):
    queries={}
    for k,arm in data["arms"].items():
        choice=arm["selected"]
        if choice is None:
            continue
        require(len(choice["paths"])==4 and
                [p["lane"] for p in choice["paths"]]==arm["lanes"],"incomplete pair")
        b,c,d=choice["states"]
        j=choice["target"]
        for path in choice["paths"]:
            require(path["output"]==j and ((b^c)>>choice["launch"])&1 and
                    (multiple or (b^c).bit_count()==1) and
                    path["path"][0][1]==(b>>choice["launch"]&1) and
                    (c^d)>>j&1 and path["path"][-1][1]==(c>>j&1),"polarity")
            for corner in CORNERS:
                uid=f"{k}-{corner}-{path['lane']:02}"
                require(uid not in queries, "duplicated test")
                queries[uid]=(path,command(path,corner))
    return queries


def run(sta,folder,files,queries,jobs):
    folder.mkdir(exist_ok=False,parents=True)
    for name,buf in zip(("chip.v","chip.sdc","chip.spef"),files[1:4],strict=True):
        (folder/name).write_bytes(buf)
    for c in CORNERS:
        (folder/(c+".lib")).write_bytes(timing.library(c).read_bytes())

    def job(uid):
        here=folder/uid
        here.mkdir()
        (here/"study.tcl").write_text(queries[uid][1])
        result=subprocess.run([sta,"-no_init","-no_splash","-exit","study.tcl"],cwd=here,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=360)
        (here/"process.log").write_text(result.stdout)
        require(result.returncode==0 and "Error:" not in result.stdout and
                "Warning:" not in result.stdout and "END_PROBE" in result.stdout,
                uid+"\n"+result.stdout[-900:])
        return uid,(here/"result.json").read_text()

    with ThreadPoolExecutor(max_workers=jobs) as executor:
        return dict(executor.map(job,sorted(queries)))


def interpret(data,rows,*,multiple=False):
    queries=requests(data,multiple=multiple)
    require(set(rows)==set(queries),"missing directed timing report")
    scores={}
    for uid,(path,script) in queries.items():
        body=rows[uid]
        result=evaluate("period",path,body)
        if result["status"]=="exact":
            require(result["required_fs"]>0,"nonpositive register period")
        scores[uid]=dict(result,script_sha256=digest(script.encode()),
                         report_sha256=digest(body.encode()))
    outcomes={}
    for key,arm in data["arms"].items():
        chosen=arm["selected"]
        if chosen is None:
            outcomes[key]=dict(status="no_common_path",cleared=False)
            continue
        deltas=[]
        controls=[]
        statuses=Counter()
        for c in CORNERS:
            rows=[scores[f"{key}-{c}-{lane:02}"] for lane in arm["lanes"]]
            statuses.update(r["status"] for r in rows)
            if all(r["status"]=="exact" for r in rows):
                a,b,x,y=[r["required_fs"] for r in rows]
                deltas.extend((x-a,y-b))
                controls.append(min(a,b,x,y)-data["references"][c])
        if statuses["exact"]!=12:
            outcomes[key]=dict(status="unresolved",returned=dict(statuses),cleared=False)
            continue
        direction=chosen["winner"]
        gap=min(deltas) if direction==0 else -max(deltas)
        margin=min(gap,min(controls))
        sdf=min(chosen["sdf_control_fs"],chosen["sdf_pair_fs"][direction])
        require(sdf==chosen["score_fs"],"inconsistent SDF hypothesis")
        outcomes[key]=dict(status="exact",declared_winner=direction,
                  zero=select.classifier(deltas,min(controls),0),
                  radius25=select.classifier(deltas,min(controls)),gaps_fs=deltas,
                  declared_gap_fs=gap,reference_gaps_fs=controls,directed_margin_fs=margin,
                  sdf_margin_fs=sdf,cleared=min(sdf,margin)>50000,
                  nominal=min(sdf,margin)>0)
    return {"paths":scores,"outcomes":outcomes}


def index(files,data,original):
    catalog={key:[] for key in data["arms"]}
    prior=None if data["role"]=="development" else select.selections(original)
    result=paths.frame(files,data["panel"],data["references"],prior,catalog=catalog)
    require(all(formatted(v)==formatted(data[k]) for k,v in result.items()),
            "different catalog or hypothesis")
    require(data["net"]==files[0]["netlist"]==digest(files[1]) and
            data["sdc_sha256"]==digest(files[2]) and data["spef_sha256"]==digest(files[3]) and
            data["sdf_sha256"]=={k:digest(v) for k,v in files[4].items()},"model file mismatch")
    return catalog


def compute(sta,fetch,jobs):
    verify()
    designs=frozen()
    output=stage.OUT/"analysis"
    output.mkdir(exist_ok=False,parents=True)
    print("BEFORE CONDITIONAL STA. Verified public SV5 receipt",LOCK,flush=True)
    for k,data in designs.items():
        files=record(k,fetch)
        original=designs["area" if k in HISTORY else "two"]
        catalog=pack(index(files,data,original))
        (output/(k+"-catalog.json")).write_bytes(formatted(catalog))
        functional=gates.simulate(stage.OUT/"gates"/k,files[1],data,original)
        queries=requests(data)
        bodies=run(sta,stage.OUT/"queries"/k,files,queries,jobs)
        raw=pack(bodies)
        require(unpack(raw)==bodies,"report archive")
        report=interpret(data,bodies)
        report.update(label=k,simulation=functional,prior=LOCK,
                      selected=digest(formatted(data)),reports_sha256=raw["sha256"],
                      catalog_sha256=catalog["sha256"],device_tested=False,approved=False,
                      evidence="asic_model",libraries={c:digest(timing.library(c).read_bytes())
                                                      for c in CORNERS})
        (output/(k+"-reports.json")).write_bytes(formatted(raw))
        (output/(k+"-evaluation.json")).write_bytes(formatted(report))
        print(k,Counter(p["status"] for p in report["paths"].values()),
              {n:r["cleared"] for n,r in report["outcomes"].items()},functional,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sta",type=Path,required=True)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--jobs",type=int,choices=range(1,9),default=2)
    a=p.parse_args()
    compute(a.sta.resolve(),a.fetch,a.jobs)
