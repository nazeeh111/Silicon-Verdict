"""Registered 2 by 2 DSP follow-up. Stop after choosing SDF stimuli."""
from collections import defaultdict
from pathlib import Path
import argparse
import json

from asic.accumulator.proof import canonical
from characterization.library import verify
from manufacturing.comparison import CORNERS,fs
from manufacturing.records import digest,formatted,require
from . import archives,controls,evidence,gates,paths,replay,stage
from transitions import FULL,score

ROWS=("single_static","all_static","single_active","all_active")
PLAN=stage.BASE/"extension.md"
SCREEN="feedback-extend"
TAG="two"


def clocked(net,tables,lane,xy):
    """For every toggling D, retain only a unique, stable-side propagation chain."""
    pop=paths.Feedback(*xy)
    cone=net.cone(lane)
    values=net.evaluate(lane,cone,pop)
    _,state,_=paths.census(*xy)
    mapping=[]
    for bit,end in enumerate(cone[2]):
        cap=net.source[f"lane_{lane}.sampled[{bit}]"]
        changed=state[0][bit]^state[1][bit]
        valid=0
        grouped=defaultdict(list)
        for arc in paths.trace_back(net,values,end,changed):
            source=canonical(net.pins[arc.launch]["Q"])
            launch=int(source[-2])
            require(source==f"q{lane}[{launch}]" and not valid&arc.mask
                    and arc.mask&changed==arc.mask,"foreign or duplicate source")
            valid|=arc.mask
            timing={c:score(tbl,arc,cap) for c,tbl in tables.items()}
            grouped[launch].append((arc,timing,cap,values))
        mapping.append((dict(grouped),valid,changed))
    return mapping


def indices(mask):
    for j,b in enumerate(mask.to_bytes(8192,"little")):
        while b:
            yield 8*j+(b&-b).bit_length()-1
            b&=b-1


def trial(net,lanes,xy,launch,bit,quad,word,limits,pair,ctrl,winner):
    a,b=word%256,word//256
    c=paths.coefficient(a,b,*xy)
    d=paths.coefficient(a,c,*xy)
    require((b^c)>>launch&1 and (c^d)>>bit&1,"missing transition")
    rows=[paths.describe(net,lane,bit,word,route)
          for lane,route in zip(lanes,quad,strict=True)]
    require(all(canonical(p["path"][0][0])==f"q{p['lane']}[{launch}]"
                and p["path"][0][1]==(b>>launch&1) and p["path"][-1][1]==(c>>bit&1)
                for p in rows),"disagreement on launch bit")
    gap,direction=paths.margins(quad,limits)
    require((gap,direction)==(ctrl,pair),"changed score")
    return dict(ab=[a,b],states=[b,c,d],launch=launch,target=bit,paths=rows,
                sdf_pair_fs=pair,sdf_control_fs=ctrl,winner=winner,
                score_fs=min(ctrl,pair[winner]),references=limits)


def arm(net,tables,xy,lanes,static,active):
    single=sum(paths.census(*xy)[2])
    banks=[clocked(net,tables,lane,xy) for lane in lanes]
    stats={k:dict(changed=0,stable=0,common_launch=0,pair_only=0,joint=0,classes=0)
           for k in ROWS}
    choices=dict.fromkeys(ROWS)
    digest_rows=[]
    for bit in range(8):
        items=[b[bit] for b in banks]
        changed=items[0][2]
        require(all(b[2]==changed for b in items),"different arithmetic")
        stable=FULL
        for _,mask,_ in items:
            stable&=mask
        for k,s in stats.items():
            population=single if k.startswith("single") else FULL
            s["changed"]+=(changed&population).bit_count()
            s["stable"]+=(stable&population).bit_count()
        used=0
        for launch in range(8):
            sets=[item[0].get(launch,[]) for item in items]
            for mask,quad in paths.groups(sets):
                require(mask&stable==mask and not used&mask,"overlapping witnesses")
                used|=mask
                ctrl,pair=paths.margins(quad,static)
                slow={c:min(fs(v[1][c]["period_ps"][0]) for v in quad) for c in CORNERS}
                restricted=mask&single
                digest_rows.append([bit,launch,digest(mask.to_bytes(8192,"little")),
                                   mask.bit_count(),restricted.bit_count(),slow,pair])
                for k,s in stats.items():
                    domain=restricted if k.startswith("single") else mask
                    if not domain:
                        continue
                    n=domain.bit_count()
                    s["classes"]+=1
                    s["common_launch"]+=n
                    s["pair_only"]+=n*int(max(pair)>50000)
                    if k.endswith("active"):
                        candidates=[(word,min(slow[c]-active[c][word] for c in CORNERS))
                                    for word in indices(domain)]
                        s["joint"]+=sum(min(v,max(pair))>50000 for _,v in candidates)
                    else:
                        candidates=[((domain&-domain).bit_length()-1,ctrl)]
                        s["joint"]+=n*int(min(ctrl,max(pair))>50000)
                    for winner in (0,1):
                        word,margin=min(candidates,key=lambda z:(-min(pair[winner],z[1]),z[0]))
                        temp=dict(score_fs=min(margin,pair[winner]),winner=winner,target=bit,
                                  ab=[word%256,word//256])
                        if choices[k] is None or paths.edge_key(temp)<paths.edge_key(choices[k]):
                            refs={c:active[c][word] for c in CORNERS} if k.endswith("active") else static
                            choices[k]=trial(net,lanes,xy,launch,bit,quad,word,refs,pair,margin,winner)
    for k,s in stats.items():
        require(0<=s["joint"]<=s["pair_only"]<=s["common_launch"]<=s["stable"]<=s["changed"]
                and bool(s["joint"])==bool(choices[k] and choices[k]["score_fs"]>50000),
                "screen totals")
    return stats,choices,digest_rows


def match(result,prior):
    for k,v in result["arms"].items():
        p=prior["arms"][k]
        old=p["selected"]
        selected=v["choices"]["single_static"]
        require(all(formatted(old[key])==formatted(item) for key,item in selected.items()
                    if key!="references"),"original selection did not reproduce")
        s=v["stats"]["single_static"]
        for field in ("changed","classes","stable","pair_only","joint"):
            require(s[field]==sum(x[field] for x in p["counts"]),"different original census")
        require(s["common_launch"]==s["stable"],"missing single-bit source")


def scan(files,prior,curve):
    net=paths.Network(files[1])
    tables={c:paths.Delays(net,files[4][c]) for c in CORNERS}
    report=dict(schema="sv5-dsp-extension-1",evidence="asic_model",approved=False,
                device_tested=False,prior=digest(formatted(prior)),plan=digest(PLAN.read_bytes()),
                gds=files[0]["gds_sha256"],net=files[0]["netlist"],controls=controls.summary(curve),
                arms={})
    groups={}
    for k,p in prior["arms"].items():
        stats,choices,classes=arm(net,tables,p["coefficients"],p["lanes"],prior["references"],curve)
        old=p["selected"]
        word=old["ab"][0]+256*old["ab"][1]
        refs={c:curve[c][word] for c in CORNERS}
        gap=min(fs(r["timing"][c]["period_ps"][0])-refs[c] for r in old["paths"] for c in CORNERS)
        score=min(gap,old["sdf_pair_fs"][old["winner"]])
        groups[k]=classes
        report["arms"][k]=dict(stats=stats,choices=choices,class_digest=digest(formatted(classes)),
                            original_active=dict(sdf_control_fs=gap,score_fs=score,references=refs))
        print(k,"old timing with changed control",score,
              [(label,s["joint"],choices[label]["score_fs"] if choices[label] else None)
               for label,s in stats.items()],flush=True)
    match(report,prior)
    return report,groups


def references(files):
    net=paths.Network(files[1])
    tables={c:paths.Delays(net,files[4][c]) for c in CORNERS}
    return controls.enumerate_controls(net,tables)


def replay_first(files,prior):
    # Use the original code path before any expanded query.
    catalog=replay.index(files,prior,prior)
    expected=json.loads((archives.RECORDS/"two-evaluation.json").read_bytes())
    require(replay.pack(catalog)["sha256"]==expected["catalog_sha256"],"original class archive")


def screen(sta,fetch,jobs):
    verify()
    prior=replay.frozen()[TAG]
    files=evidence.record(TAG,fetch)
    replay_first(files,prior)
    print("Original DSP selections, controls and all 1,048 common classes reproduced.",flush=True)
    home=stage.OUT/"analysis"
    home.mkdir(parents=True,exist_ok=False)
    base=references(files)
    checks=controls.gates_for_controls(base)
    empty=dict(prior,arms={})
    sim=gates.simulate(stage.OUT/"controls",files[1],empty,empty,extra=checks)
    print("Control only",sim,flush=True)
    query=controls.requests(base)
    raw=replay.run(sta,stage.OUT/"ref-query",files,query,jobs)
    rows,curve=controls.timing(base,raw)
    print("Exact control paths",len(query),controls.summary(curve),flush=True)
    report,groups=scan(files,prior,curve)
    report.update(control_rows=rows,simulation=sim)
    for k,v in {"extension":report,"classes":replay.pack(groups),"control-reports":replay.pack(raw)}.items():
        (home/(k+".json")).write_bytes(formatted(v))
    print("CONTROL_AND_SDF_ONLY",digest(formatted(report)),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sta",required=True,type=Path)
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--jobs",type=int,default=2,choices=range(1,9))
    a=p.parse_args()
    screen(a.sta.resolve(),a.fetch,a.jobs)
