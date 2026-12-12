"""Compare the published SV3 cohort or enforce the freeze before held-out placement."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import subprocess
import traceback

from flow import (BUILD, BASE, ORIENT, OUT, analyze, archive, encoded, hashfile, layout,
                  mapped, pdk, require)
from candidates import PHASES, census, inputs
from reader import inspect


def environment():
    return dict(yosys=subprocess.check_output(["yosys","-V"],text=True).strip(),
                openroad=subprocess.check_output(["openroad","-version"],text=True).strip(),
                sta=subprocess.check_output(["sta","-version"],text=True).strip(),
                image="ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07")


def do(job,group,stage):
    t,m = job
    candidate = BUILD/(t+"_"+m)
    record = dict(task=t,method=m,success=False,group=group,stage=stage)
    try:
        if stage=="map":
            record["mapped_proof"] = mapped(candidate,*PHASES[group][t],m)
            analyze(candidate,"net.v","tt")
        else:
            for side in ORIENT:
                record[side] = layout(candidate,side)
        record["success"]=True
    except Exception:
        record["failure"] = traceback.format_exc()[-3000:]
        print(t,m,record["failure"],flush=True)
    archive(candidate,record)
    return record["success"]


def batch(group, stage):
    jobs=census(group)
    with ThreadPoolExecutor(max_workers=3) as executor:
        ok = list(executor.map(lambda j:do(j,group,stage),jobs))
    require(all(ok),f"{sum(ok)}/{len(jobs)} {stage} succeeded. Preserve every failure.")
    panel = []
    for t,m in jobs:
        data = (OUT/(t+"_"+m+".json")).read_bytes()
        row = inspect(data,group,t,m,stage=="physical")
        if "routes" in row:
            print(t,m,"ideal",row["ideal"]["period_fs"],"extracted",
                  [(s["eligible"],s["views"]["tt"]["period_fs"]) for s in row["routes"].values()],flush=True)
        panel.append(row)
    result = dict(schema="sv4-frame-1",group=group,stage=stage,device_tested=False,
                  evidence="asic_implementation_model",tools=environment(),panel=panel)
    (OUT/(stage+".json")).write_bytes(encoded(result))
    print(stage,group,hashfile(OUT/(stage+".json")),len(panel),"cases verified",flush=True)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=["train","prepare","evaluate"])
    args=p.parse_args()
    pdk(False)
    OUT.mkdir(exist_ok=True,parents=True)
    group="train" if args.stage=="train" else "test"
    fpga = inputs(group,OUT/"fpga.csv" if group=="test" else None)
    before = batch(group,"map")
    require(all(a["rtl_sha256"]==b["rtl"] for a,b in zip(fpga,before["panel"])), "graph digest")
    if args.stage=="evaluate":
        from forecast import verify
        from binding import check_offline
        for label in ("train","prepare"):
            check_offline(label)
        print("Verified public forecast before any held-out ASIC placement",
              verify(OUT/"map.json",OUT/"fpga.csv"),flush=True)
    if args.stage!="prepare":
        after = batch(group,"physical")
        require([dict((k,v) for k,v in row.items() if k!="routes") for row in after["panel"]]
                ==before["panel"],"placement altered pre-placement evidence")
        if args.stage=="evaluate":
            from outcome import evaluate
            result = evaluate(OUT,OUT)
            print("Timing eligibility",result["primary_available"],result["eligible"],flush=True)
            print("Planned comparisons",result["contrasts"],flush=True)
            print("All selectors",result["selectors"],flush=True)
            for name in ("physical.json","periods.csv","pairs.csv","decisions.csv","summary.json"):
                reference = BASE/"records"/name
                if reference.exists():
                    require(reference.read_bytes()==(OUT/name).read_bytes(), "reproduction drift "+name)
    else:
        print("Preparation only. No held-out ASIC placement requested.")


if __name__=="__main__":
    main()
