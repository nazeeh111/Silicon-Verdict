"""Count distinct state pairs, unioning successful output bits before counting."""
import argparse
from base64 import b64encode,b64decode
from collections import Counter
import json
from pathlib import Path

from manufacturing.comparison import CORNERS,fs
from manufacturing.records import require,formatted,digest
from . import archives,audit,controls,evidence,expand,followup,paths,replay,stage

DATA=archives.RECORDS
RETURN="544a7306e332b48bb5bd738152bf73b673f5d7bd38d905b0ae3c7cda729a25d7"
METRICS=("common_launch","pair_only","joint")


def returned():
    report,receipt=archives.read(followup.EVALUATION,["followup.json"])
    require(digest(formatted(receipt))==RETURN and
            receipt["manifest"]["head_sha"]=="85fdf58184f5e0899e17aa2798484ba7f2880e94","replay origin")
    return report["followup.json"],receipt


def masks(net,tables,arm,curve,static):
    """Bitset cells indexed by A + 256 B. A word may satisfy several bit tests."""
    xy=arm["coefficients"]
    banks=[expand.clocked(net,tables,i,xy) for i in arm["lanes"]]
    _,state,flips=paths.census(*xy)
    single=sum(flips)
    ledger={k:{metric:[0]*8 for metric in METRICS} for k in expand.ROWS}
    for bit in range(8):
        for source in range(8):
            groups=[b[bit][0].get(source,[]) for b in banks]
            for domain,quad in paths.groups(groups):
                bounds=[[list(map(fs,v[1][c]["period_ps"])) for v in quad] for c in CORNERS]
                dominance=any(all(row[j^2][0]>row[j][1]+50000 for row in bounds
                    for j in (i,i+1)) for i in (0,2))
                limits={c:min(v[0] for v in row)-50000 for c,row in zip(CORNERS,bounds)}
                reference=all(static[c]<limits[c] for c in CORNERS)
                if dominance:
                    hit=bytearray(8192)
                    for w in expand.indices(domain):
                        if all(curve[c][w]<limits[c] for c in CORNERS):
                            hit[w//8]|=1<<(w%8)
                    active=int.from_bytes(hit,"little")
                else:
                    active=0
                for k,v in ledger.items():
                    pop=domain&single if k.startswith("single") else domain
                    require(not v["common_launch"][bit]&pop,"multiple path classes")
                    v["common_launch"][bit]|=pop
                    if dominance:
                        v["pair_only"][bit]|=pop
                        v["joint"][bit]|=(active&pop if k.endswith("active") else pop if reference else 0)
    return ledger


def encode(arms):
    return {name:{k:{metric:[b64encode(v.to_bytes(8192,"little")).decode() for v in words]
                      for metric,words in book.items()} for k,book in part.items()}
            for name,part in arms.items()}


def summarize(raw,prior,plan):
    table={}
    for arm in prior["arms"]:
        table[arm]={}
        x,y=prior["arms"][arm]["coefficients"]
        _,states,flips=paths.census(x,y)
        changing=0
        for old,new in zip(*states):
            changing|=old^new
        require(changing.bit_count()==65280 and sum(flips).bit_count()==2048,"word domain")
        for k in expand.ROWS:
            total=(2048 if k.startswith("single") else 65280)
            pop=sum(flips) if total==2048 else changing
            row=dict(eligible_words=total,quiet_excluded=256)
            before=[pop]*8
            counts=plan["arms"][arm]["stats"][k]
            for metric in METRICS:
                values=[]
                selected=0
                for j,item in enumerate(raw[arm][k][metric]):
                    b=b64decode(item,validate=True)
                    mask=int.from_bytes(b,"little")
                    require(len(b)==8192 and mask&before[j]==mask and
                            mask&(states[0][j]^states[1][j])==mask,"mask outside domain")
                    values.append(mask)
                    selected|=mask
                require(len(values)==8 and sum(v.bit_count() for v in values)==counts[metric],
                        "bit accounting")
                row[metric+"_words"]=selected.bit_count()
                row[metric+"_overlap"]=counts[metric]-selected.bit_count()
                before=values
            row["unresolved_words"]=total-row["joint_words"]
            pick=plan["arms"][arm]["choices"][k]
            if pick:
                word=pick["ab"][0]+256*pick["ab"][1]
                require(bool(before[pick["target"]]>>word&1)==(pick["score_fs"]>50000),
                        "selected word membership")
            table[arm][k]=row
    return table


def deep(fetch):
    from characterization.library import verify
    verify(fetch)
    prior,plan,receipt=followup.frozen()
    raw=archives.raw(receipt,expand.SCREEN,fetch)
    files=evidence.record("two",fetch)
    expand.replay_first(files,prior)
    base=expand.references(files)
    prefix="audit/recurrence/analysis/"
    reports=replay.unpack(json.loads(raw[prefix+"control-reports.json"]))
    checks,curve=controls.timing(base,reports)
    data,groups=expand.scan(files,prior,curve)
    require(groups==replay.unpack(json.loads(raw[prefix+"classes.json"])),"changed classes")
    data.update(control_rows=checks,simulation=plan["simulation"])
    require(formatted(data)==formatted(plan),"hypothesis mismatch")
    new,r=returned()
    raw=archives.raw(r,followup.EVALUATION,fetch)
    logs=json.loads(raw[prefix+"followup-raw.json"])
    outcomes=followup.results(prior,plan,replay.unpack(logs))
    require(formatted(outcomes)==formatted(new["results"]) and new["report_sha256"]==logs["sha256"],
            "recomputed directed scores")
    empty,probes=followup.trials(prior,plan,base)
    body,counts=followup.gates.build(empty,empty,extra=probes)
    require(new["simulation"]["testbench"]==digest(body.encode()) and
            all(new["simulation"][k]==v for k,v in counts.items()),"gate replay binding")
    net=paths.Network(files[1])
    tables={c:paths.Delays(net,raw) for c,raw in files[4].items()}
    sets=encode({k:masks(net,tables,p,curve,prior["references"]) for k,p in prior["arms"].items()})
    return sets


def audit_return(plan,prior):
    report,_=returned()
    require(report["prior"]==followup.LOCK and report["physical"] is report["approved"] is False,
            "release gate")
    tasks,ids=followup.tasks(prior,plan)
    require(report["commands"]==len(tasks)==60 and report["cells"]==sum(map(len,ids.values()))==144,
            "query multiplicity")
    previous={r["script_sha256"] for r in json.loads((DATA/"two-evaluation.json").read_bytes())
              ["paths"].values()}
    unique=set()
    passed=[]
    counts=Counter()
    for name,label,data in followup.cases(prior,plan):
        r=report["results"][name][label]
        counts[r["status"]]+=1
        if data is None:
            require(r["status"]=="no_common_path","unsupported success")
            continue
        arm=data["arms"][name]
        item=arm["selected"]
        require(set(r["paths"])==set(ids[name,label]),"lost device lane")
        for uid,p in r["paths"].items():
            require(p["script_sha256"]==ids[name,label][uid],"timing query")
            unique.add(p["script_sha256"])
        result=audit.directed(arm,item,name,data,dict(paths=r["paths"],outcomes={name:r}))
        if result["joint"]>50000:
            passed.append([name,label])
    require(unique==set(tasks) and len(unique-previous)==24,"reused timing commands")
    return dict(comparisons=dict(counts),supported=passed,unique=len(unique),new=len(unique-previous))


def audit_all(verify_raw,fetch,create):
    prior,plan,_=followup.frozen()
    target=DATA/"members.json"
    if verify_raw or create:
        distinct=deep(fetch)
        if create:
            with target.open("xb") as f:
                f.write(formatted(replay.pack(distinct)))
    raw=replay.unpack(json.loads(target.read_bytes()))
    if verify_raw or create:
        require(raw==distinct,"different state memberships")
    counts=summarize(raw,prior,plan)
    report=dict(schema="sv5-words-v1",physical=False,approved=False,
                prior=followup.LOCK,return_digest=RETURN,members=digest(target.read_bytes()),
                distinct=counts,conditional=audit_return(plan,prior))
    filename=DATA/"population.json"
    if create:
        with filename.open("xb") as out:
            out.write(formatted(report))
    require(filename.read_bytes()==formatted(report),"changed coverage")
    for k,r in counts.items():
        print(k,[(s,b["common_launch_words"],b["pair_only_words"],b["joint_words"]) for s,b in r.items()])
    print(report["conditional"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",action="store_true")
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--create",action="store_true")
    a=p.parse_args()
    audit_all(a.raw or a.fetch,a.fetch,a.create)
