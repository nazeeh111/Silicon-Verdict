"""Audit whether the published timing summaries contain the paths under study.

This replay requires only Python, Git and the pinned source and report objects.
No timing paths are recomputed in this script. For a fresh analysis, use
manufacturing.experiments and the pinned OpenSTA build.
"""
import argparse
import json
import math
from pathlib import Path
import re
import tempfile

from characterization.exercise.polarity import AUDIT, VIEW, mounts, raw
from manufacturing.experiments import endpoints, is_phase, is_ring
from manufacturing.prove import state_map
from manufacturing.records import HERE, TOP, digest, formatted, require

OUT = HERE/"comparison"/"coverage.json"


def audit(name, record, signed, folder):
    manifest = json.loads(raw(record["tree"], "manifest.json"))
    require(manifest["html_url"] == record["run"] and manifest["conclusion"] == "success",
            "layout run changed")

    def source(key):
        payload = raw(record["tree"], key)
        require(digest(payload) == manifest["files"][key], "changed primary report "+key)
        return payload

    net = source("submission/"+TOP+".v")
    require(record["netlist"] == digest(net), "different gate netlist")
    _, _, groups = state_map(net.decode(), is_ring(name))
    metrics = json.loads(source("final/metrics.json"))
    unavailable = sorted(k for k, v in metrics.items()
                         if type(v) is float and not math.isfinite(v))
    require(all(k.split("__corner:")[0] == "timing__setup_r2r__ws" for k in unavailable),
            "unreviewed metric unavailable")
    require(all(math.isfinite(metrics["timing__"+mode+"__ws"]) for mode in ("setup","hold")),
            "missing global check")
    top = {}
    for path in sorted(manifest["files"]):
        if not path.endswith("/max.rpt"):
            continue
        starts = re.findall(r"^Startpoint: \S+ \((.+?)\)$", source(path).decode(), re.M)
        ins = starts.count("input port clocked by clk")
        regs = starts.count("rising edge-triggered flip-flop clocked by clk")
        require(ins+regs == len(starts) == len(groups)+8, "unexpected setup census")
        top[path.split("/")[-2]] = dict(input_start=ins, register_start=regs)
    require(len(top) == 3, "missing implementation corners")
    modes = ["reg","held"] + (["select"] if is_phase(name) else [])
    counts = {}
    for c in VIEW:
        counts[c] = {}
        for mode in modes:
            for timing in ("max","min"):
                suffix = mode+"_"+timing+".json"
                key = f"audit/experiments/{name}/{c}/"+suffix
                body = raw(AUDIT, key)
                require(digest(body) == signed[key], "raw checks changed "+key)
                checks = json.loads(body)["checks"]
                require(all(math.isfinite(p["slack"]) for p in checks), "nonfinite raw check")
                counts[c][mode+"_"+timing] = len(checks)
                (folder/suffix).write_bytes(body)
            # This includes the endpoint identities, not just total counts.
            derived = endpoints(folder, mode, groups)
            require(derived == record["timing"][c][mode], "different score "+name+" "+c+" "+mode)
    return dict(gds_sha256=record["gds_sha256"], raw_check_counts=counts, registers=len(groups),
                global_setup_report_sources=top, unavailable_summary_fields=unavailable,
                physical_observations=0, electrical_exceptions=record["electrical_exceptions"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--write", type=Path, help="emit a candidate report to a new file")
    a = p.parse_args()
    records, signed = mounts(a.fetch)
    base = HERE.parent/"build"
    base.mkdir(exist_ok=True)
    report = {}
    with tempfile.TemporaryDirectory(dir=base, ignore_cleanup_errors=True) as temp:
        for k, v in records.items():
            item = audit(k, v, signed, Path(temp))
            print(k, len(item["unavailable_summary_fields"]), item["raw_check_counts"]["tt"], flush=True)
            report[k] = item
    if a.write:
        with a.write.open("xb") as f:
            f.write(formatted(report))
    else:
        require(OUT.read_bytes() == formatted(report), "replay changed")
    print("Verified archived checks against the actual register maps for", len(report), "layouts.")


if __name__ == "__main__":
    main()
