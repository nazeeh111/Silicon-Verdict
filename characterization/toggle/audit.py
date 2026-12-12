"""Rescore the published perturbation experiment without invoking a timing tool."""
import argparse
import csv
import io
import json
from pathlib import Path

from manufacturing.comparison import ARMS, CORNERS
from manufacturing.records import REPOSITORY, digest, formatted, require, tree
from characterization.paired.replay import evaluate, tests
from .frame import OUT, PLAN, selection
from .run import prior, requests


def archive(mode, actual=None):
    pins = json.loads((OUT/"builds.json").read_bytes())[mode]
    base = OUT/mode
    raw = (base/"manifest.json").read_bytes()
    require(pins["timing_manifest"] == digest(raw), "timing manifest hash")
    desc = json.loads(raw)
    require(desc["html_url"] == REPOSITORY+"/actions/runs/"+pins["timing_run"] and
            desc["path"] == ".github/workflows/stimulus.yml" and desc["conclusion"] == "success",
            "analysis provenance")
    names = ["trials","paths","selection","implementation","gates","reports"]
    require(set(desc["files"])=={"audit/"+n+".json" for n in names}, "incomplete analysis")
    data = {}
    for name in names:
        path = "audit/"+name+".json"
        if actual is not None:
            require(raw == actual["manifest.json"] and
                    digest(actual[path]) == desc["files"][path],"changed Git object")
        if name=="reports":
            if actual is not None:
                data[name] = json.loads(actual[path])
            continue
        body = (base/(name+".json")).read_bytes()
        require(digest(body)==desc["files"][path], "edited "+name)
        data[name] = json.loads(body)
    return data


def check_receipts(mode, actual=None):
    data = archive(mode,actual)
    record = data["implementation"]
    require(record["run"] == REPOSITORY+"/actions/runs/"+json.loads(
        (OUT/"builds.json").read_bytes())[mode]["run"], "unrecognized build")
    require(record["id"] == "toggle_"+mode and record["transition"]["one_transition"]=="equivalent"
            and record["transition"]["registers"]==record["registers"]==400 and
            record["transition"]["negative_controls"]==["d","clock","reset","out"] and
            record["gate_checks"]==29005 and record["tiles"]=="1x2" and len(record["prechecks"])==10
            and not record["electrical_exceptions"] and record["setup_slack_ns"]>0
            and record["hold_slack_ns"]>0 and record["physical"] is record["submission_allowed"] is False
            and len(set(record["select_capture_pins"]))==99,"missing physical implementation checks")
    require(record["strategy"]=={"area":"AREA 0","delay":"DELAY 4"}[mode], "different mapping")
    if mode == "area":
        lock = json.loads((OUT/"lock.json").read_bytes())
        raw = json.loads((OUT/mode/"manifest.json").read_bytes())
        require(lock["algorithm_commit"]==raw["head_sha"] and
                lock["development_gds_sha256"]==record["gds_sha256"] and
                lock["physical"] is False and not lock["authorized_for_testing"], "wrong development record")
        require(set(raw["files"])=={"audit/"+name for name in lock["files"]},"locked inventory")
        for key, receipt in lock["files"].items():
            require(receipt["sha256"]==raw["files"]["audit/"+key], "pre-transfer commitment changed")
            if key!="reports.json":
                require((OUT/mode/key).stat().st_size==receipt["bytes"], "size changed")
        for key, trial in lock["trials"].items():
            row=data["selection"]["comparisons"][key]
            pick=row["selected"]
            require(trial==dict(exact_classes=row["exact"],stimulus=pick["stimulus"],
                    target_bit=pick["target"],predicted_faster=pick["direction"],
                    development_minimum_margin_fs=pick["score_fs"],predict_clears_25ps=True),
                    "different pre-transfer choice")
    locked = prior(mode)
    trials = data["trials"]
    before = digest(formatted(trials))
    queue = requests(trials)
    require(before==digest(formatted(trials)), "changed request schedule")
    probes = data["paths"]
    require(set(probes)==set(queue), "incomplete timing requests")
    if "reports" in data:
        require(set(data["reports"])==set(probes),"missing path reports")
        for key,raw in data["reports"].items():
            result = dict(**evaluate("lead",queue[key][0],raw), report_sha256=digest(raw.encode()))
            require(result==probes[key],"raw path did not reproduce")
    current = selection(mode,record,trials,probes,locked)
    require(current==data["selection"] and current["physical"] is current["approved_for_testing"] is False,
            "choice or evidence changed")
    if any(x["selected"] is not None for x in current["comparisons"].values()):
        bench, counts = tests("lead",current)
        require(data["gates"]==dict(**counts,netlist_sha256=record["netlist"],
                test_sha256=digest(bench.encode()),false_pin_rejected=True,physical=False),
                "wrong functional gate test")
    else:
        require(data["gates"] is None, "no available trial")
    return current


def summary(results):
    buf = io.StringIO()
    w = csv.writer(buf,lineterminator="\n")
    w.writerow("implementation contrast classes exact a0 b0 a1 b1 output_bit predicted_faster "
               "pair_min_fs control_min_fs score_fs clears_25ps sdf_clears_25ps".split())
    for mode,d in results.items():
        for k in ARMS:
            v = d["comparisons"][k]
            pick = v["selected"]
            values = ([""]*11 if not pick else
                      [*pick["stimulus"],pick["target"],pick["direction"],pick["gap_fs"],
                       pick["control_gap_fs"],pick["score_fs"],pick["clears_25ps"],pick["sdf_clears_25ps"]])
            w.writerow([mode,k,v["assessed"],v["exact"],*values])
    return buf.getvalue().encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--local-objects",action="store_true")
    g.add_argument("--fetch",action="store_true")
    p.add_argument("--write",type=Path)
    args=p.parse_args()
    all_results={}
    refs=json.loads((OUT/"builds.json").read_bytes())
    for mode in ["area","delay"]:
        if mode not in refs or "timing_tree" not in refs[mode]:
            require(mode=="delay","missing development data")
            continue
        source = (tree(refs[mode]["timing_tree"],args.fetch)
                  if args.fetch or args.local_objects else None)
        all_results[mode]=check_receipts(mode,source)
    content = summary(all_results)
    print(content.decode().strip())
    if args.write:
        with args.write.open("xb") as f:
            f.write(content)
    else:
        require((OUT/"contrasts.csv").read_bytes()==content,"different trial table")


if __name__=="__main__":
    main()
