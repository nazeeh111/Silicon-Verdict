"""Recover simulator observations from immutable Git evidence without executing archives.

Keep names, tool versions, report sets and script bodies strict. The nonrouted
phase has no side directories. For prior tasks the independent left and right
jobs must have identical mappings, simulation traces and ideal path totals.
"""

import argparse
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

from manufacturing.records import REPOSITORY, digest, formatted, require, tree

from . import blocks, eda, inspect_run, issue

PILOT = ("50523476761", "a10290952fdbd72ec44f6006445036514e1407bf")
SOURCE = """read_verilog dut.v reference.v
prep -top compare -flatten
check -assert
sat -verify -prove wrong 0
sat -prove mutation 0
"""
ICE = """read_verilog dut.v serial.v
synth_ice40 -top serial -json chip.json
check -assert
stat
"""
LIB = ".work/cmos/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
MAP = f"""read_verilog dut.v
synth -top top -flatten -noabc
ltp -noff
write_json generic.json
read_liberty -lib -ignore_miss_func ../../../../{LIB}
abc -liberty ../../../../{LIB}
clean
check -assert
read_verilog wrapper.v
hierarchy -check -top wrapper
flatten
splitnets
opt_clean -purge
check -assert
stat -liberty ../../../../{LIB}
write_verilog -noattr -noexpr net.v
"""


def registered(side):
    lib = ("../" * (5 if side else 4)) + LIB
    target = "routed.v" if side else "net.v"
    return f"""read_liberty -ignore_miss_func {lib}
read_verilog {target} oracle.v
prep -top check -flatten
async2sync
dffunmap
opt_clean
check -assert
sat -verify -set rstn 1 -seq 3 -prove-skip 2 -prove wrong 0 -show a,b
sat -set rstn 1 -seq 3 -prove-skip 2 -prove mutation 0 -show a,b
"""


def reports(doc, files, target, side):
    require(doc["schema"] == "sv-trace-implementation-1", "record version")
    if target == "fpga":
        require(
            files["source.ys"] == SOURCE and files["ice.ys"] == ICE, "FPGA commands"
        )
        require(
            "nextpnr-0.11.1-79-g22c5adf4" in doc["pnr"]
            and "670-g2b8d42dc0" in doc["simulator"]
            and "5053d0e26" in doc["yosys"],
            "FPGA versions",
        )
    else:
        require(
            doc["container"] == eda.IMAGE
            and doc["road"] == "lln-26.4.post5"
            and doc["sta"] == "3.1.0"
            and "b4c586fd37d0ec61bb38fc1a85fd6a2fde48fcd1" in doc["yosys"],
            "ASIC versions",
        )
        require(
            files["map.ys"] == MAP and files["proof.ys"] == registered(None),
            "ASIC commands",
        )
        if side:
            require(
                files[side + "/proof.ys"] == registered(side), "routed proof sequence"
            )
    require(
        {p.split("/", 1)[0] for p in files if "/" in p} == ({side} if side else set()),
        "wrong route directories",
    )


def certified(run, sha, stage, download=False):
    require(
        re.fullmatch(r"[0-9]{10,12}", run) and re.fullmatch(r"[0-9a-f]{40}", sha),
        "evidence address",
    )
    raw = tree(sha, download)
    data = raw.pop("manifest.json")
    raw.pop("README.md")  # archive index, outside the selected report set
    receipt = json.loads(data)
    head = receipt["head_sha"]
    require(
        receipt["conclusion"] == "success"
        and receipt["run_attempt"] == 1
        and receipt["html_url"] == REPOSITORY + "/actions/runs/" + run
        and receipt["path"] == ".github/workflows/reproduce.yml"
        and re.fullmatch("[0-9a-f]{40}", head),
        "unrecognized run",
    )
    (artifact,) = receipt["artifacts"]
    require(
        artifact["name"] == f"audit-trace-{stage}-{head}"
        and artifact["selected"] == len(raw)
        and re.fullmatch("sha256:[0-9a-f]{64}", artifact["digest"])
        and receipt["files"] == {k: digest(v) for k, v in raw.items()},
        "manifest",
    )
    pin = {
        "run": run,
        "git": sha,
        "head": head,
        "manifest": digest(data),
        "artifact": artifact["digest"],
        "records": len(raw),
        "start": receipt["created_at"],
        "finish": receipt["updated_at"],
    }
    return pin, raw


def name(task, target, side):
    prefix = f"audit/trace/records/{task['operation']}-{task['width']}-{task['method']}-{target}"
    return prefix + ("-" + side if side else "") + ".json"


def examine(raw, task, target, side):
    item = raw.pop(name(task, target, side))
    info, files = inspect_run.unpack(item)
    reports(info, files, target, side)
    result = (
        inspect_run.read_fpga(task, files)
        if target == "fpga"
        else inspect_run.read_asic(task, files, side)
    )
    require(
        info["task"] == task
        and info["stage"] == target
        and info["side"] == side
        and info["physical"] is info["approved"] is False
        and info["success"] is True
        and formatted(info["result"]) == formatted(result),
        "recovered observations",
    )
    return result


def measure(raw, task, phase):
    require(phase in ("prior", "pilot", "new", "evaluate"), "unknown phase")
    fields = {}
    if phase != "evaluate":
        fields["fpga"] = examine(raw, task, "fpga", None)
    if phase == "new":
        fields["ideal"] = examine(raw, task, "asic", None)
    else:
        layouts = {}
        for side in ("left", "right"):
            actual = examine(raw, task, "asic", side)
            layouts[side] = actual.pop("physical_estimate")
            require(
                fields.setdefault("ideal", actual) == actual,
                "remapping differed across sides",
            )
        fields["layouts"] = layouts
    fields["source"] = task["sha256"]
    return fields


def inventory(label, phase, experiments, download=False):
    content = issue.read()
    if phase == "pilot":
        require(label == "pilot", "pilot identity")
        tasks = [blocks.identity(*t) for t in blocks.PILOT]
    else:
        obj = content["tasks"][label]
        require(
            (phase == "prior") == (obj["population"] == "prior"),
            "prior and later mixed",
        )
        tasks = [
            obj["decisions"][m]["task"]
            for m in blocks.METHODS
            if obj["decisions"][m]["alias"] == m
        ]
    pin, items = certified(*experiments, phase, download)
    observed = {}
    for t in tasks:
        key = (
            t["operation"] + "-" + str(t["width"]) if phase == "pilot" else t["method"]
        )
        require(key not in observed, "duplicate circuit")
        observed[key] = measure(items, t, phase)
    require(not items, "unexpected report files")
    return {"case": label, "phase": phase, "basis": pin, "results": observed}


def stats(doc):
    c = Counter()
    for sample in doc["results"].values():
        c["unique"] += 1
        c["vectors"] += sample.get("fpga", {}).get("simulated", 0)
        c["pre_limits"] += sum(v["limits"] for v in sample["ideal"]["ideal"].values())
        for layout in sample.get("layouts", {}).values():
            c["layouts"] += 1
            c["ok"] += layout["clean"]
            c["markers"] += layout["router_markers"]
            c["antenna"] += layout["antenna"]
            for v in layout["timing"].values():
                c["limits"] += v["limits"]
                c["coverage"] += not v["constrained"]
                c["timing"] += int(
                    v["hold_fs"] < 0 or not 0 < v["period_fs"] <= 20000000
                )
    return dict(c)


def pilot(download=False):
    d = inventory("pilot", "pilot", PILOT, download)
    totals = stats(d)
    require(
        totals["ok"] == totals["layouts"] == 6 and totals["vectors"] == 400,
        "pilot coverage",
    )
    return d


def capture(case, stage, run, dest):
    # Maintainer convenience only. Published replays always pin the object ID.
    require(re.fullmatch("[0-9]{10,12}", run), "numeric ID")
    sha = subprocess.check_output(
        ["git", "rev-parse", "--verify", "origin/codex/evidence-" + run + "^{commit}"],
        text=True,
    ).strip()
    d = inventory(case, stage, (run, sha))
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / (stage + "-" + case + ".json")
    data = formatted(d)
    if target.exists():
        require(data == target.read_bytes(), "different data at existing address")
    else:
        with target.open("xb") as stream:
            stream.write(data)
    print(case, stage, run, digest(data)[:12], stats(d), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pilot", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--out", type=Path, default=eda.OUT / "reconstructed")
    cli.add_argument("cases", nargs="*", help="CASE/PHASE/RUN, already fetched locally")
    a = cli.parse_args()
    if a.pilot:
        print("pilot", PILOT, stats(pilot(a.fetch)), flush=True)
    for spec in a.cases:
        c, s, r = spec.split("/")
        capture(c, s, r, a.out)
