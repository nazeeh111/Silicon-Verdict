"""Synthetic threshold fixture on published *functional* gate bytes. No instruments.

Only the one target bit on each participating lane is delayed. The timing
and the sampled waveforms are invented here to stress the raw-file checks.
This cannot estimate the success probability of any real experiment.
"""
import argparse
import json
from pathlib import Path

from . import phase, relative, toggle
from .model import dumps, expected, require, sha
from .reach import archived, CORNERS, STUDY


def endpoints():
    bus=json.loads((STUDY/"diagnosis.json").read_bytes())["layouts"]["area"]["bus"]
    data=bytes.fromhex(bus["responses"])
    require(len(data)==432==bus["count"],"gate replay length")
    spec=toggle.source()
    out=[]
    for i,v in enumerate(spec["vectors"]):
        both=[]
        for sign in range(2):
            pos=108*i+54*sign
            ref=expected(*(v[2:] if sign else v[:2]),7)
            frame=list(data[pos:pos+54])
            require(frame==expected(*v[:2],6)+ref+v+[83,86]+ref,"gate replay order")
            both.append(dict(vector=v,before=frame[:16],after=frame[16:32],
                             diag=frame[32:38],again=frame[38:]))
        out.append(both)
    return out


def settings(c,grid):
    # Artificial units and levels are limited to the software parser.
    def channel(k):
        return dict(plane="synthetic-"+k,threshold_mv=500,delay_ps=0,u_ps=1,u_mv=2)
    scope=dict(id="no-scope",select=channel("select"),clock=channel("clock"),
               valid_from="2000-01-01T00:00:00Z",valid_until="2000-01-02T00:00:00Z",
               min_mv=-50,max_mv=1000,low_max_mv=80,high_min_mv=800,max_sample_ps=2,
               min_guard_ps=40,min_high_ps=40,deskew_u_ps=1,jitter_ps=2,spread_ps=5,
               max_error_ps=10,reference_ps=0,reference_u_ps=1,drift_ps=5)
    return dict(lab_id="software",device_id="fixture",lot_id="none",condition_id=c,
                run_id="toy-"+c,voltage_mv=1000,temperature_c=0,tolerance_mv=10,
                tolerance_c=2,u_mv=1,u_c=0.5,scope=scope,grid_ps=grid,repeats=2,
                early_ps=-100,late_ps=max(grid)+100,seed=761)


def waveform(delay, spacing=2):
    """Two ideal steps, no physical generator or simulated noise model."""
    return [[q,900*int(q>=0),900*int(delay<=q<delay+80)]
            for q in range(min(-80,delay-80), max(84,delay+160),spacing)]


def trial(c, stage, arms, gates, offsets, dest, anchor_error):
    path = dest / c
    path.mkdir(exist_ok=False)
    ctrl=stage["control"][c]
    actual_anchor_ps=round(ctrl/1000)
    # A known shared shift and a deliberately biased independent estimate.
    supposed_anchor_ps=actual_anchor_ps+anchor_error
    grid=[supposed_anchor_ps+x for x in offsets]
    procedure=path/"FIXTURE.txt"
    procedure.write_text("Artificial timing fixture for software testing only.\n"
                         f"Static view {c}. Model anchor {actual_anchor_ps} ps. "
                         f"Estimator shift {anchor_error} ps.\n")
    f=toggle.bind(settings(c,grid),procedure.read_bytes(),fixture=True)
    lock=path/"fixture.json"
    lock.write_text(dumps(f)+"\n")
    frozen=sha(lock)
    raw=path/"synthetic.jsonl"
    with raw.open("x") as out:
        print(dumps(toggle.header(f,frozen)),file=out)
        for action in toggle.commands(lock):
            event=action["event"]
            kind,i,_,delay=event
            row=dict(utc="2000-01-01T12:00:00Z",event=event,samples=waveform(delay))
            if i!=-1:
                require(["capture",255,0,1,delay] in action["operations"], "controller capture")
                old,new=gates[i]
                dut=dict(old if kind=="early" else new)
                if kind=="sample":
                    name=next(k for k,v in f["arms"].items() if v["vector"]==i)
                    arm=arms[name]
                    row_times=stage["arms"][name]["t"][c]
                    # Put each faster threshold 25 ps later and its competitor
                    # 25 ps earlier. Delay the selected bit of stale results.
                    received=new["after"].copy()
                    for pos,lane in enumerate(arm["lanes"]):
                        faster=(pos<2)==(arm["predicted_faster"]=="direct")
                        target_fs=row_times[pos]-ctrl+actual_anchor_ps*1000+(25000 if faster else -25000)
                        if delay*1000<=target_fs:
                            mask=1<<arm["target_bit"]
                            received[lane]=(received[lane]&~mask)|(old["after"][lane]&mask)
                    dut.update(after=received,again=received.copy())
                row.update(dut=dut,voltage_mv=1000,temperature_c=0)
            print(dumps(row),file=out)
    summary=toggle.replay(lock,raw,frozen,procedure)
    require(summary["events"]==114 and summary["evidence"]=="toggle_fixture"
            and all(r["status"]=="agrees" for r in summary["comparisons"].values()),
            "synthetic bracket check")
    (path/"report.json").write_text(dumps(summary)+"\n")
    return dict(view=c,anchor_bias_ps=anchor_error,events=summary["events"],fixture_sha256=sha(raw))


def run(dest):
    data=archived()
    plan=relative.checked(data,25,10,17)
    require(plan["feasible"],"grid unavailable")
    gates=endpoints()
    dest.mkdir(parents=True,exist_ok=False)
    trials=[trial(c,data["stages"]["area"],data["arms"],gates,plan["grid_ps"],dest,bias)
            for c,bias in zip(CORNERS,(-17,0,17))]
    result=dict(schema="sv-virtual-grid-v1",evidence="toggle_fixture",device_tested=False,
                invented_waveforms=True,physical_observations=0,trials=trials)
    (dest/"fixture-archive.json").write_text(dumps(result)+"\n")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    print(dumps(run(p.parse_args().out)))
