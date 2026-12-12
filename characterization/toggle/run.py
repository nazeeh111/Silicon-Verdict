"""Perform pin-exact timing on the development pool or replay a sealed holdout."""
import argparse
import concurrent.futures
import json
from pathlib import Path
import subprocess

from manufacturing.records import digest, formatted, require
from manufacturing.comparison import CORNERS
from characterization.library import CMOS, LIB, verify
from characterization.paired.replay import command, evaluate, simulate
from .frame import DEST, OUT, PLAN, frame, implementation, restore, selection


def library(corner):
    return CMOS/"lib"/LIB[corner].name.replace("sg13g2", "sg13cmos5l")


def prepare_query(row, corner):
    # Relative references let identical queries share one immutable set of inputs.
    script = command("lead",row).replace("read_liberty cells.lib",f"read_liberty ../{corner}.lib")
    for leaf in ["chip.v","chip.sdc","chip.spef"]:
        script = script.replace(" "+leaf+"\n"," ../"+leaf+"\n")
    return script


def requests(rows):
    queue = {}
    for group in rows.values():
        for trial in group["classes"]:
            links = []
            for path in trial["paths"]:
                lookup = {}
                for c in CORNERS:
                    tcl = prepare_query(path,c)
                    marker = digest(tcl.encode())
                    prior = queue.setdefault(marker,(path,tcl))
                    require(prior[0]["path"]==path["path"] and prior[1]==tcl,
                            "query does not uniquely identify the expected path")
                    lookup[c] = marker
                links.append(lookup)
            trial["queries"] = links
    return queue


def run_batch(base, sta, files, batch, jobs):
    folder = base/"jobs"
    folder.mkdir(parents=True,exist_ok=True)
    _,net,sdc,spef,_ = files
    for k,v in [("chip.v",net),("chip.sdc",sdc),("chip.spef",spef)]:
        (folder/k).write_bytes(v)
    for c in CORNERS:
        (folder/(c+".lib")).write_bytes(library(c).read_bytes())

    def run(key):
        path, script = batch[key]
        sub = folder/key
        sub.mkdir(exist_ok=True)
        (sub/"run.tcl").write_text(script)
        (sub/"result.json").write_bytes(b"")
        p = subprocess.run([sta,"-no_init","-no_splash","-exit","run.tcl"],cwd=sub,
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=360)
        (sub/"process.log").write_text(p.stdout)
        require(not p.returncode and "END_PROBE" in p.stdout and "Error:" not in p.stdout and
                "Warning:" not in p.stdout, "OpenSTA process "+key+"\n"+p.stdout[-1200:])
        raw = (sub/"result.json").read_bytes()
        return key, dict(**evaluate("lead",path,raw),report_sha256=digest(raw)), raw.decode()

    paths = {}
    reports = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        for i,(key,row,body) in enumerate(pool.map(run,sorted(batch)),1):
            paths[key] = row
            reports[key] = body
            if not i%100:
                print(i,"of",len(batch),"complete",flush=True)
    return paths,reports


def prior(mode):
    if mode=="area":
        return None
    expected = json.loads((OUT/"builds.json").read_bytes())["delay"]["forecast"]
    raw = (OUT/"area"/"selection.json").read_bytes()
    result = json.loads(raw)
    require(digest(raw)==expected and result["mode"]=="area" and
            result["plan_sha256"]==digest(PLAN.read_bytes()), "changed study or prediction")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["area","delay"])
    parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--sta",type=Path)
    parser.add_argument("--jobs",type=int,default=2,choices=range(1,9))
    parser.add_argument("--check",action="store_true")
    a=parser.parse_args()
    base = DEST/a.mode
    data = base/"records"
    data.mkdir(parents=True,exist_ok=True)
    verify()
    locked = prior(a.mode)
    files = restore(a.mode,a.fetch)
    print("Reconstructed",files[0]["gds_sha256"],"from",files[0]["run"], flush=True)
    rows = frame(a.mode,files,locked)
    queue = requests(rows)
    print("Class counts", {k:len(row["classes"]) for k,row in rows.items()},
          len(queue),"distinct path queries",flush=True)
    (data/"trials.json").write_bytes(formatted(rows))
    if a.sta is None:
        print("No STA requested. Stopping before computing path scores.")
        return
    sta = a.sta.resolve()
    record = implementation(a.mode, files, sta, base)
    (data/"implementation.json").write_bytes(formatted(record))
    paths,reports = run_batch(base,sta,files,queue,a.jobs)
    outcome = selection(a.mode,record,rows,paths,locked)
    for arm, item in sorted(outcome["comparisons"].items()):
        picked = item["selected"]
        print(arm, item["exact"], "exact", "no joint witness" if picked is None else
              tuple(picked[k] for k in ("stimulus","target","direction","score_fs","clears_25ps")),
              flush=True)
    gates = (simulate("lead",outcome,files[1],base/"simulation")
             if any(v["selected"] for v in outcome["comparisons"].values()) else None)
    for name,v in [("selection",outcome), ("paths",paths), ("reports",reports), ("gates",gates)]:
        body = formatted(v)
        (data/(name+".json")).write_bytes(body)
    for path in sorted(data.glob("*.json")):
        print(path.name, path.stat().st_size, digest(path.read_bytes()))
        if a.check and path.name not in {"reports.json","trials.json"}:
            require(path.read_bytes()==(OUT/a.mode/path.name).read_bytes(),"different "+path.name)
    print("All outputs are modeled. No submission or device test.")


if __name__=="__main__":
    main()
