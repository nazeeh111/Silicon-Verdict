"""Compare routed follow-ups with the matched two-tile control.

The select phase and periodic launch endpoints have different meanings.
Only raw implementation reports appear here. No trial on hardware is implied.
"""
import argparse
from collections import Counter
import json
from math import isfinite
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from .records import HERE, REPOSITORY, TOP, digest, formatted, require, tree, check, from_zip
from .prove import prove, state_map
from .features import extract
from characterization.library import CMOS, LIB, verify

ROOT = HERE.parent
OUT = ROOT/"build"/"experiments"
sys.path.insert(0, str(ROOT/"asic"))
import stage_counter
import stage_factorial
import stage_phase

# Evidence and unmodified source-kit commits are pinned separately.
EXPERIMENTS = {
    "plain": ("48945883912","b068fa99d12d18191baae1f34374f1ab28a4bb26",
              "659cf8ac328d4e3900d3ec6f97227db2468a7a10","1x2","area"),
    "ring": ("48945889774","7d5ff6944f419a393f1635ff8ff3a8c6f6f3157a",
             "35590e975cf5accdd239e61cec307984e838a479","1x2","area"),
    "dual": ("48945894384","7c02a5bd04c66896125f74b181ba5cc64ebb7f92",
             "2cde82eba61a9fb1a7ca442b515929bef595aaeb","1x2","area"),
    "reference": ("48936182704","2c162310f78ade9ed62de24ebaae37e77a7d4113",
                  "05f49faa05832a10335cfe633c3331abd09b37a1","1x2","delay"),
    "counter_two": ("48941617128","cbd138c427e9ea5fd33a6e81393f86092d452195",
                    "088fe4de19533b2e3d7608fec827c2db9b0c8375","1x2","delay"),
    "phase_two": ("48940586938","c5bf7ed8b4c04aec4a0a331c0bc03bfc766f7665",
                  "1e9ed1aacf998eeb6d247dfd1603b886c6db27f7","1x2","area"),
    "phase_four_area": ("48942712209","cfde1a53f3afff3f02e89d1808a0645ad8189a98",
                        "5af794c8986e0c492cdbdd8cf1efc98033a96634","2x2","area"),
    "phase_four": ("48940259623","fc42b50ec5831515cc0b7d2129913c6b5205d352",
                   "3f9d40eccdacb88ae40ee0b463b1f096d1143349","2x2","delay"),
}


def is_phase(label):
    return label.startswith("phase") or label=="dual"


def is_ring(label):
    return label.startswith("counter") or label in ("ring","dual")


def validate(label, fetch):
    run,evidence,source,size,mode = EXPERIMENTS[label]
    archive = tree(evidence, fetch)
    manifest = json.loads(archive["manifest.json"])
    require(manifest["html_url"]==REPOSITORY+"/actions/runs/"+run and
            manifest["conclusion"]=="success", "unexpected run")
    for k, sha in manifest["files"].items():
        require(digest(archive[k])==sha, "record mismatch "+k)
    blob = tree(source,fetch)["tt_submission.zip"]
    actual, = [i for i in manifest["artifacts"] if i["name"]=="tt_submission"]
    require("sha256:"+digest(blob)==actual["digest"], "unverified archive")
    files = from_zip(blob)
    for k in manifest["files"]:
        if k.startswith("submission/"):
            require(files["tt_"+k]==archive[k], "kit differs from evidence")
    dest = OUT/label
    dest.mkdir(exist_ok=True, parents=True)
    phase = is_phase(label)
    ring = is_ring(label)
    if label in stage_factorial.MODES:
        staged=stage_factorial.stage(label)
        extra,total={"plain":("PASS trials=276",15180),
                     "ring":("EDGE PASS cycles=512 added=1537",16717),
                     "dual":("PHASE PASS combinations=512 checks=8192",24909)}[label]
    elif phase:
        staged = dest/"staged"
        stage_phase.stage(size, staged, mode)
        extra, total = "PHASE PASS combinations=512 checks=8192",23372
    elif ring:
        stage_counter.stage()
        staged = stage_counter.OUT
        extra, total = "EDGE PASS cycles=512 added=1537",16717
    else:
        staged = ROOT
        extra, total = "PASS trials=276",15180
    for k in ("src/project.v","src/config.json","info.yaml"):
        ref = staged/k if (staged/k).is_file() else ROOT/k
        require(files[k]==ref.read_bytes(), "unreproducible input "+k)
    require(extra.encode() in archive["gatelevel/results.xml"], "missing gate checks")
    # Retain the known failing four-tile delay map as a negative result.
    failed_fanout = 1 if label=="phase_four" else 0
    stats = check(manifest,archive,gate_count=total,expected_fanout_faults=failed_fanout)
    stats["electrical_exceptions"] = {"max_fanout":failed_fanout} if failed_fanout else {}
    stats["submission_allowed"] = False
    net = archive[f"submission/{TOP}.v"].decode()
    _,_,groups = state_map(net,ring)
    metrics = json.loads(archive["final/metrics.json"])
    sdc = archive[f"final/sdc/{TOP}.sdc"]
    require(b"-period 20.0000" in sdc and b"set_clock_uncertainty 0.2500" in sdc and
            b"set_input_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {ui_in[0]}]" in sdc,
            "timing definitions changed")
    require(metrics["design__instance__count"]-metrics["design__instance__count__class:fill_cell"]==
            metrics["design__instance__count__stdcell"], "cell count includes fill")
    stats.update(id=label, tiles=size, strategy=mode, registers=len(groups),
                 logic_cells=metrics["design__instance__count__stdcell"],
                 gate_checks=total, stdcell_utilization=metrics["design__instance__utilization__stdcell"],
                 netlist=digest(net.encode()), kit=digest(blob), tree=evidence, kit_tree=source,
                 evidence="asic_implementation", physical=False)
    return stats,net,archive[f"submission/{TOP}.nom.spef"],sdc,groups


def endpoints(folder, tag, groups, select_targets=None):
    # Source clock to destination setup. Slack is in seconds in the JSON output.
    # For a primary input remove the 4 ns external arrival allowance. At hold,
    # positive Δ means the select signal can precede the edge by that amount.
    roles = {}
    details = {}
    expected = {k+"/D" for k,g in groups.items() if tag=="reg" or g.startswith("capture_")}
    if tag == "select" and select_targets is not None:
        # Some experiments perturb only A[0]. The echo and XOR results
        # then change on bit zero alone. All perturbable pins are required.
        require(len(select_targets)==99 and select_targets <= expected, "invalid single-bit coverage")
        expected=select_targets
    for kind in ("max","min"):
        records = json.loads((folder/f"{tag}_{kind}.json").read_bytes())["checks"]
        seen=set()
        pick=max if kind=="max" else min
        for row in records:
            key = row["endpoint"]
            require(row["path_type"]==kind and row["type"]=="check" and
                    key.endswith("/D") and key not in seen and key[:-2] in groups,
                    "unexpected path "+key)
            seen.add(key)
            dst=groups[key[:-2]]
            src=row["startpoint"]
            if tag=="select":
                require(src=="ui_in[0]", "foreign select path")
                if not dst.startswith("capture_"):
                    continue
            else:
                require(src.endswith("/Q") and src[:-2] in groups, "foreign launch path")
                if dst.startswith("capture_"):
                    # In non-case-analyzed phase runs the alternate data
                    # originates at the input storage bank.
                    require(groups[src[:-2]] in ("inputs","launch_"+dst[-2:]), "shared arithmetic bank")
            slack = row["slack"]*1e12
            margin = (20000-slack if kind=="max" else slack) - (4000 if tag=="select" else 0)
            require(isfinite(margin) and -10000<margin<25000, "invalid margin")
            old=roles.setdefault(dst,{})
            if kind not in old or pick(old[kind],margin)==margin:
                old[kind]=margin
                details.setdefault(dst,{})[kind]=[src,key]
        require(expected<=seen, f"{tag} {kind} missing {len(expected-seen)} required endpoints")
    scores={k:{q:round(x,3) for q,x in v.items()} for k,v in roles.items()}
    controls=[k for k in scores if not k.startswith("capture_") or k in {"capture_00","capture_01","capture_14"}]
    limiting=max(controls,key=lambda k:scores[k]["max"])
    limit=scores[limiting]["max"]
    veto=[i for i in range(2,14) if scores[f"capture_{i:02d}"]["max"]<=limit]
    signs = {}
    for i,j,pairs in ((2,7,[(3,6),(4,5)]),(8,13,[(9,12),(10,11)])):
        for a,b in pairs:
            delta = [round(scores[f"capture_{x:02d}"]["max"]-scores[f"capture_{y:02d}"]["max"],3)
                     for x,y in ((a,i),(b,j))]
            signs[f"{a}/{b}"] = dict(challenger_minus_direct_ps=delta,
                                      strict_same_order=delta[0]*delta[1]>0,
                                      any_veto=any(x in veto for x in (a,b,i,j)))
    return dict(paths_ps=scores, worst_pins=details, limiting=limiting, control_ps=limit,
                possible_veto=veto, comparisons=signs, endpoint="select_lead" if tag=="select" else "register_period")


def timing(sta,label,corner,net,spef,sdc,groups,force_held=False,select_targets=None):
    folder = OUT/label/corner
    folder.mkdir(exist_ok=True,parents=True)
    for name,raw in [("chip.v",net.encode()),("chip.spef",spef),("chip.sdc",sdc)]:
        (folder/name).write_bytes(raw)
    lib=CMOS/"lib"/LIB[corner].name.replace("sg13g2","sg13cmos5l")
    shutil.copyfile(lib,folder/"cells.lib")
    phase=is_phase(label) and not force_held
    proc=subprocess.run([str(sta.resolve()),"-no_init","-no_splash","-exit",str(HERE/"extra.tcl")],
                        cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                        env={**os.environ,"SV_PHASE":"yes" if phase else "no"}, timeout=360)
    (folder/"sta.log").write_text(proc.stdout)
    if (proc.returncode or "REPORTS_COMPLETE" not in proc.stdout or "Error:" in proc.stdout or
            f"REGISTER_CENSUS {len(groups)}" not in proc.stdout):
        raise ValueError(proc.stdout[-1800:])
    require(not (folder/"limits.rpt").read_text().strip(), "pulse or electrical limits")
    require(not (folder/"setup.rpt").read_text().strip(), "setup checks")
    pulse = (folder/"pulse.rpt").read_text()
    require("slack (MET)" in pulse, "missing pulse check")
    ann=(folder/"annotation.rpt").read_text().strip().splitlines()
    missing = [i.strip() for i in ann[1:-1]]
    require(ann[-1]=="Found 0 partially unannotated drivers." and
            ann[0]==f"Found {len(missing)} unannotated drivers.", "annotation format")
    for pin in missing:
        inst=pin.split("/")[0]
        require(re.fullmatch(r"clkload\d+/X",pin) and re.search(r"\b"+inst+r"\s+\(\.A\([^)]+\)\);",net),
                "unexplained driver "+pin)
    violations = (folder/"fanout.rpt").read_text().strip()
    require(bool(violations) == (label=="phase_four"), "unexpected fanout "+violations[:280])
    mode = "select" if phase else "held"
    result = dict(corner=corner, library_sha256=digest(lib.read_bytes()), dummy_outputs=missing, fanout_report=violations,
                  reg=endpoints(folder,"reg",groups))
    result[mode] = endpoints(folder,mode,groups,select_targets)
    if phase:
        # The first process sets constant 0xff for input setup. The second
        # starts from a pristine constraint state and holds 0xd0 for the pair.
        companion=timing(sta,label,corner,net,spef,sdc,groups,force_held=True)
        require(companion["reg"]==result["reg"],"unrestricted STA replay differs")
        result["held"]=companion["held"]
    if corner=="tt":
        result["held_features"]=extract((folder/"held_max.json").read_bytes(),net,groups,
                                         result["held"]["paths_ps"])
    print(label, corner, result["reg"]["possible_veto"], mode, result[mode]["possible_veto"])
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--fetch",action="store_true")
    p.add_argument("--sta",type=Path)
    p.add_argument("--prove",action="store_true")
    p.add_argument("--only",choices=list(EXPERIMENTS))
    args=p.parse_args()
    if args.sta or args.prove:
        verify()
    for label in ([args.only] if args.only else EXPERIMENTS):
        stats,net,spef,sdc,groups=validate(label,args.fetch)
        print(label,Counter(groups.values()),stats,flush=True)
        if args.sta:
            stats["timing"]={k:timing(args.sta,label,k,net,spef,sdc,groups) for k in LIB}
        if args.prove and is_phase(label):
            from bench.test_phase_stream import waveform_test
            cells=[CMOS/"verilog"/("sg13cmos5l_"+k+".v") for k in ("udp","stdcell")]
            source=OUT/label/"timed_control.v"
            source.write_text(net)
            stats["phase_bus_checks"]=waveform_test(cells+[source],OUT/label/"program")
        if args.prove:
            lib=CMOS/"lib"/"sg13cmos5l_stdcell_typ_1p20V_25C.lib"
            stats["transition"],_=prove(OUT/label/"formal",net,lib,is_ring(label),is_phase(label))
        (OUT/label/"record.json").write_bytes(formatted(stats))


if __name__ == "__main__":
    main()
