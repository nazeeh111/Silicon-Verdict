"""Verify workflow provenance plus every original submission and signoff byte."""
import argparse
import json
import re
from pathlib import Path

from manufacturing.records import (REPOSITORY, check, compare, digest, formatted, from_zip,
                                   require, tree)
from asic.accumulator import evidence as prior
from characterization.paired.search import SDF
from .stage import TOP, MODES, SPEC, BASE, project, forecast

PINS=BASE/"input"
HISTORY=("area","area1","area2","area3","clock35")
DESIGNS=HISTORY+("two",)


def inputs(key,fetch=False):
    mode=key.removesuffix("-repeat")
    require(mode in MODES,"unknown DSP layout")
    pin=json.loads((PINS/(key+".json")).read_bytes())
    require(all(re.fullmatch("[a-f0-9]{40}",pin[k]) for k in ("revision","kit_tree","evidence"))
            and re.fullmatch("[0-9]+",pin["run"]), "invalid pin")
    files=tree(pin["evidence"],fetch)
    meta=files.pop("manifest.json")
    files.pop("README.md")
    manifest=json.loads(meta)
    require(digest(meta)==pin["manifest_sha256"] and manifest["head_sha"]==pin["revision"]
            and manifest["conclusion"]=="success" and manifest["run_attempt"]==1
            and manifest["path"]==".github/workflows/recurrence.yaml"
            and manifest["html_url"]==REPOSITORY+"/actions/runs/"+pin["run"], "source identity")
    require({name:digest(data) for name,data in files.items()}==manifest["files"],
            "unverified physical artifact")
    blob=tree(pin["kit_tree"],fetch)["tt_submission.zip"]
    item,=[v for v in manifest["artifacts"] if v["name"]=="tt_submission"]
    require("sha256:"+digest(blob)==item["digest"] and len(blob)==item["size_in_bytes"],
            "changed kit archive")
    members=from_zip(blob)
    require((BASE/"forecast.json").read_bytes()==formatted(forecast()),"different DSP source")
    data=project(mode)
    for path in ("src/project.v","src/config.json","info.yaml","docs/info.md","LICENSE"):
        require(data[path].encode()==members[path],"staged source mismatch "+path)
    for name,content in files.items():
        if name.startswith("submission/"):
            require(members["tt_"+name]==content,"submission mismatch "+name)
    require(b"PASS trials=260 checks=12480 guards=37" in files["gatelevel/results.xml"],
            "incomplete functional simulator")
    return pin,manifest,files,blob


def record(key,fetch=False):
    if key in HISTORY:
        return prior.record(key,fetch)
    mode=key.removesuffix("-repeat")
    p,meta,files,blob=inputs(key,fetch)
    report=check(meta,files,gate_count=12480,gate_trials=260)
    width,height=SPEC[mode]
    require(abs(report["area_um2"]-width*height)<0.5,"wrong footprint")
    base="submission/"+TOP
    net=files[base+".v"]
    sdc=files["final/sdc/"+TOP+".sdc"]
    require(b"-period 20.0000" in sdc and b"set_clock_uncertainty 0.2500" in sdc,
            "clock differs from protocol")
    spef=files[base+".nom.spef"]
    sdfs={c:files[f"final/sdf/nom_{n}/{TOP}__nom_{n}.sdf"] for c,(n,_) in SDF.items()}
    m=json.loads(files["final/metrics.json"])
    report.update(tiles=MODES[mode],evidence="asic_implementation",physical=False,
                  approved_for_submission=False,stage=key,run_receipt=p,
                  forecast=digest((BASE/"forecast.json").read_bytes()),
                  netlist=digest(net),rtl_sha256=digest(project(mode)["src/project.v"].encode()),
                  sdc_sha256=digest(sdc),sdf_sha256={c:digest(b) for c,b in sdfs.items()},
                  gate_checks=12480,gate_trials=260,guard_checks=37,kit_sha256=digest(blob),
                  logic_cells=m["design__instance__count__stdcell"],
                  utilization=m["design__instance__utilization__stdcell"],electrically_eligible=True)
    return report,net,sdc,spef,sdfs


def repeat(key,fetch=False):
    first,second=[inputs(tag,fetch)[1:3] for tag in (key,key+"-repeat")]
    require(first[0]["html_url"]!=second[0]["html_url"],"not a repeat")
    return compare((first,second),gate_count=12480,gate_trials=260)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("key",choices=DESIGNS+("two-repeat",))
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--repeat",action="store_true")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    report=repeat(a.key,a.fetch) if a.repeat else record(a.key,a.fetch)[0]
    if a.out:
        with a.out.open("xb") as f:
            f.write(formatted(report))
    print(formatted(report).decode())
