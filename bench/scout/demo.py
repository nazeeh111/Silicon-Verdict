"""Offline controls for the two-stage procedure, using invented timing.

Starting words come from two actual functional HDL simulations. Waveforms,
environment readings, error locations, shifts and timing are all artificial.
"""
from argparse import ArgumentParser
from pathlib import Path
import json

from . import gates, lineage, rig
from ..accumulator_demo import cases
from ..grid_demo import settings, waveform
from ..model import dumps, require, sha

HERE = Path(__file__).resolve().parent
CASES = {
    "early":[("ff",-500000)]*3,
    "late":[("ss",500000)]*3,
    "center":[("tt",0)]*3,
    "mixed":[("ss",-498125),("ff",195833),("tt",-31111)],
}


def config(name):
    cfg = settings(name,[0,5000])
    cfg.pop("grid_ps")
    cfg["early_ps"] = -1500
    scope = cfg.pop("scope")
    cfg["scope"] = {s:dict(scope) for s in ("rise","fall")}
    return cfg


def response(f, data, frames, name, event):
    kind,i,rep,q,sign = event
    pilot = kind=="pilot"
    old = kind=="early"
    if pilot:
        corner,z = CASES[name][i]
        old = q*1000 <= data[1][corner]+z+25000
    frame = frames[int(not pilot)][2*i+int(not old)]
    after = frame["after"].copy()
    if kind == "score":
        view,z = CASES[name][i]
        for key,spec in f["arms"].items():
            if spec["vector"]!=i:
                continue
            for j,k in enumerate(spec["lanes"]):
                fast = (j<2)==(spec["shorter"]=="direct")
                threshold = data[2][view,key][j]+z+(25000 if fast else -25000)
                if q*1000<=threshold:
                    after[k] ^= 1<<spec["bit"]
    return dict(frame,after=after,again=after.copy())


def simulate(root, name, frames, data):
    folder = root/name
    folder.mkdir(parents=True,exist_ok=False)
    procedure = folder/"fixture.txt"
    procedure.write_text("Software fixture. No equipment or physical observations.\n")
    cfg = config(name)
    (folder/"settings.json").write_text(dumps(cfg)+"\n")
    f = rig.bind(cfg,procedure.read_bytes(),True)
    parent = folder/"parent.json"
    parent.write_text(dumps(f)+"\n")
    published = sha(parent)
    (folder/"parent.sha256").write_text(published+"\n")
    pilot = None
    for stage in ("pilot","score"):
        source = folder/(stage+".jsonl")
        clock = "2000-01-01T12:00:00Z" if pilot is None else "2000-01-01T12:01:00Z"
        with source.open("x") as stream:
            commands = rig.commands(f,published,pilot)
            print(dumps(next(commands)),file=stream)
            for item in commands:
                event = item["event"]
                kind,i,rep,q,sign = event
                tx = waveform(q)
                if sign=="fall":
                    tx = [[t,900-ui,clk] for t,ui,clk in tx]
                row = dict(utc=clock,event=event,samples=tx)
                if i!=-1:
                    row.update(dut=response(f,data,frames,name,event),
                               voltage_mv=cfg["voltage_mv"],temperature_c=cfg["temperature_c"])
                print(dumps(row),file=stream)
        if stage=="pilot":
            pilot = rig.scan(f,published,source)
    a,b = rig.replay(parent,procedure,published,folder/"pilot.jsonl",folder/"score.jsonl")
    require(a==pilot and b["evidence"]=="scout_fixture"
            and all(r["status"]=="agrees" for r in b["comparisons"].values()),
            "artificial decision differs")
    path = folder/"result.json"
    path.write_text(dumps(dict(pilot=a,score=b))+"\n")
    return dict(name=name,conditions=CASES[name],pilot_events=a["events"],score_events=b["events"],
                first_pass_ps=a["first_pass_ps"],grid_lengths=list(map(len,a["score_ps"])),
                replay_sha256=sha(path),pilot_sha256=a["raw_sha256"],scoring_sha256=b["raw_sha256"])


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--record",action="store_true")
    args = p.parse_args()
    out = args.out
    out.mkdir(exist_ok=False,parents=True)
    frames = gates.read()
    data = cases()
    rows = []
    for k in CASES:
        row = simulate(out,k,frames,data)
        print(k,row["first_pass_ps"],row["grid_lengths"],row["pilot_events"]+row["score_events"],flush=True)
        rows.append(row)
    result = dict(evidence="scout_fixture",physical_observations=0,rows=rows)
    raw = (json.dumps(result,indent=2,sort_keys=True)+"\n").encode()
    expected = HERE/"current-fixtures.json"
    (out/"index.json").write_bytes(raw)
    if args.record:
        with expected.open("xb") as stream:
            stream.write(raw)
    require(expected.read_bytes()==raw,"different fixture output")
    count=lineage.history(out,json.loads(raw))
    print(count,"events checked against the original fixture")
    print("All timestamps, crossings and threshold errors are synthetic.")


if __name__=="__main__":
    main()
