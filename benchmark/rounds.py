"""Collect matched implementation results for SV Open 01, without network access.

All accepted inputs are bounded JSON. Only this checkout's emitter and pinned
flow generate HDL and tool commands. Practice rounds cannot enter standings.
"""
import argparse
import csv
import json
from pathlib import Path
import platform
from statistics import mean, median
import subprocess

import entry
from entry import require, screen, sha
from designs import SEEDS, render

ROOT = Path(__file__).resolve().parents[1]
STAGE = "ice40_route"
FIELDS = ("round","entry_id","task","stage","commit","archive_sha256","resolved",
          "unresolved","period_error","brier","regret")


def dump(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()


def git(*args):
    return subprocess.check_output(["git",*args], cwd=ROOT)


def version(*args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, text=True, timeout=30).strip().splitlines()[0]


def inventory(paths, practice):
    revision = git("rev-parse","HEAD").decode().strip()
    if not practice:
        dirty = git("status","--porcelain","--","scripts","benchmark","entries")
        require(not dirty, "use an unmodified, committed evaluator and entry tree")
    candidates = []
    ids = set()
    slots = set()
    for p in sorted(paths):
        raw = entry.read_bytes(p)
        obj = entry.decode(raw)
        candidate = entry.compile_graph(obj)
        entry.exhaustive(obj)
        if not practice:
            loc = "entries/"+obj["id"]+".json"
            require(p.resolve()==ROOT/loc and git("show",revision+":"+loc)==raw,"frozen entry expected")
        require(obj["id"].casefold() not in ids, "duplicate entry")
        ids.add(obj["id"].casefold())
        key = (obj["creator"].casefold(), obj["version"].casefold(),obj["task"],obj["forecast"]["stage"])
        require(key not in slots,"choose one declared submission per creator, version, task and stage")
        slots.add(key)
        candidates.append(dict(id=obj["id"],creator=obj["creator"],version=obj["version"],
                               task=obj["task"], source=obj["source"],forecast=obj["forecast"],
                               payload_sha256=sha(raw), rtl_sha256=sha(candidate.encode()),
                               path=str(p.relative_to(ROOT)) if p.is_absolute() and p.is_relative_to(ROOT)
                               else (str(p) if not p.is_absolute() else p.name)))
    return dict(schema="sv-open-round-v1", role="practice" if practice else "accepted",
                commit=revision, stage=STAGE, entries=candidates)


def numbers(receipt):
    require(receipt.get("sat")=="pass", "missing SAT")
    values = [receipt.get(f"seed_{s}_ps") for s in SEEDS]
    require(all(type(t) is int and t>0 for t in values), "incomplete seed record")
    require(type(receipt.get("route_ps")) is int and median(values)==receipt["route_ps"],
            "median mismatch")
    return values


def compare(candidate, receipt, baseline):
    require(receipt["entry"]==candidate["id"] and
            all(receipt[k]==candidate[k] for k in ("rtl_sha256","payload_sha256")) and
            receipt["evidence"]=="fpga_route_estimate" and receipt["checked_inputs"]==65536 and
            receipt["stage"]==candidate["forecast"]["stage"]==STAGE,"not an eligible route")
    require(baseline["task"]==candidate["task"] and baseline["method"]=="direct" and
            baseline["rtl_sha256"]==sha(render(candidate["task"],"direct").encode()),
            "wrong direct baseline")
    gaps = [a-b for a,b in zip(numbers(receipt),numbers(baseline))]
    a,b = receipt["route_ps"],baseline["route_ps"]
    result = entry.score(candidate["forecast"],STAGE,a,b)
    result.update(direct_ape=abs(candidate["forecast"]["direct_ps"]/b-1), seed_deltas_ps=gaps,
                  stable=min(gaps)>0 or max(gaps)<0, period_ps=a,direct_ps=b,
                  status="tie" if a==b else "win" if a<b else "loss")
    return result


def summarize(rows):
    """Only common, strictly resolved tasks contribute to a shared ranking."""
    grouped = {}
    for c,r in rows:
        key=(c["creator"].casefold(),c["version"].casefold())
        g=grouped.setdefault(key,{})
        require(c["task"] not in g, "multiple entries in a scored slot")
        g[c["task"]]=r
    if not grouped:
        return dict(common_tasks=[],scores=[],ranking=[])
    sets=[{k for k,v in g.items() if v["status"]!="tie"} for g in grouped.values()]
    common=sorted(set.intersection(*sets))
    scores=[]
    for (creator,version_id),g in sorted(grouped.items()):
        scores.append(dict(creator=creator, version=version_id, coverage=len(g),
                           ties=sum(x["status"]=="tie" for x in g.values()),
                           stable=sum(x["stable"] for x in g.values()),
                           all_task_regret=mean(x["decision_regret"] for x in g.values()),
                           common_brier=mean(g[t]["brier"] for t in common) if common else None,
                           common_ape=mean(g[t]["period_ape"] for t in common) if common else None))
    ordered = sorted(scores,key=lambda v:(v["common_brier"],v["common_ape"])) if common else []
    ranking=[]
    for i,obj in enumerate(ordered,1):
        if i==1 or (obj["common_brier"],obj["common_ape"])!=(ordered[i-2]["common_brier"],ordered[i-2]["common_ape"]):
            rank=i
        ranking.append(dict(rank=rank,creator=obj["creator"],version=obj["version"]))
    return dict(common_tasks=common,scores=scores,ranking=ranking)


def result_rows(lock, evidence):
    require(evidence["lock_sha256"]==sha(dump(lock)), "round drift")
    actual = {r["entry"]:r for r in evidence["implementations"]}
    expected = [c["id"] for c in lock["entries"] if c["forecast"]["stage"]==STAGE]
    require(len(actual)==len(evidence["implementations"])==len(expected)
            and set(actual)==set(expected), "missing or duplicate result")
    rows, pending, standing = [],[],[]
    for candidate in lock["entries"]:
        if candidate["forecast"]["stage"]!=STAGE:
            pending.append(dict(id=candidate["id"],stage=candidate["forecast"]["stage"]))
            continue
        receipt=actual[candidate["id"]]
        result=compare(candidate, receipt,evidence["direct"][candidate["task"]])
        rows.append((candidate,result))
        resolved=result["status"]!="tie"
        if lock["role"]=="accepted":
            standing.append(["SV-Open-01",candidate["id"],candidate["task"],STAGE,lock["commit"],
                             sha(dump(evidence)),int(resolved),int(not resolved),result["period_ape"],
                             result["brier"],result["decision_regret"]])
    board=summarize(rows)
    if lock["role"]!="accepted":
        board["ranking"]=[]
    return dict(role=lock["role"], evidence="fpga_route_estimate",stage=STAGE,
                comparisons=[dict(id=c["id"], task=c["task"], **r) for c,r in rows],
                postponed=pending,**board),standing


def run(paths, folder, practice):
    require(not folder.exists(),"choose a fresh output directory to retain earlier results")
    lock=inventory(paths,practice)
    folder.mkdir(parents=True)
    (folder/"lock.json").write_bytes(dump(lock))
    report=dict(lock_sha256=sha(dump(lock)),direct={},implementations=[],tools={})
    for candidate, src in zip(lock["entries"],sorted(paths)):
        if candidate["forecast"]["stage"]!=STAGE:
            continue
        if not report["tools"]:
            report["tools"]=dict(yosys=version("yosys","-V"),nextpnr=version("nextpnr-ice40","--version"),
                                 system=platform.system(),arch=platform.machine(),
                                 constraint=sha(screen.PCF.encode()), script=sha(screen.CIRCUIT.encode()),
                                 seeds=list(SEEDS))
        task=candidate["task"]
        if task not in report["direct"]:
            old = screen.BUILD
            try:
                screen.BUILD=folder/"baselines"
                direct,_=screen.build((task,"direct"))
                report["direct"][task]=screen.route(direct)
            finally:
                screen.BUILD=old
        report["implementations"].append(entry.evaluate(src,implement=True))
    (folder/"evidence.json").write_bytes(dump(report))
    summary,rows = result_rows(lock,report)
    (folder/"summary.json").write_bytes(dump(summary))
    with (folder/"standings.csv").open("w",newline="") as f:
        csv.writer(f,lineterminator="\n").writerows([FIELDS,*rows])
    return summary


def replay(folder):
    lock,report,summary = [json.loads((folder/name).read_bytes()) for name in
                           ("lock.json","evidence.json","summary.json")]
    require(lock["role"] in ("accepted","practice") and lock["stage"]==STAGE, "wrong round")
    expected,rows = result_rows(lock,report)
    require(expected==summary,"scores changed")
    with (folder/"standings.csv").open(newline="") as f:
        require(list(csv.reader(f))==[list(FIELDS)]+[["" if x is None else str(x) for x in row] for row in rows],
                "standings changed")
    return summary


if __name__=="__main__":
    p=argparse.ArgumentParser()
    command=p.add_mutually_exclusive_group(required=True)
    command.add_argument("--practice",type=Path,nargs="+",metavar="JSON")
    command.add_argument("--accepted",type=Path,nargs="*",metavar="JSON")
    command.add_argument("--replay",type=Path)
    p.add_argument("--out",type=Path,default=Path("build/round"))
    args=p.parse_args()
    if args.replay:
        answer=replay(args.replay)
    else:
        files=args.practice or args.accepted or sorted((ROOT/"entries").glob("*.json"))
        answer=run(files,args.out,args.practice is not None)
        require(answer==replay(args.out),"fresh replay mismatch")
    print(dump(answer).decode())
