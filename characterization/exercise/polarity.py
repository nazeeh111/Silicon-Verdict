"""Extract held-command data directions from full OpenSTA reports tied to prior paths."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from characterization.library import CMOS, LIB, verify
from manufacturing.prove import state_map
from manufacturing.records import REPOSITORY, TOP, formatted, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT / "manufacturing" / "comparison"
BUILD = ROOT / "build" / "exercise"
AUDIT = "61f16161bcb0e7b9900036413412c55126f1a2dc"
MANIFEST = "ea7ecd2398adcf9b335e2e14223d090b88609c1120fa5dd84413f5b04bbc8741"
VIEW = ("ff", "tt", "ss")
LABELS = (
    "reference",
    "counter_two",
    "plain",
    "ring",
    "dual",
    "phase_two",
    "phase_four_area",
    "phase_four",
)
EXTRA = ROOT / "manufacturing" / "extra.tcl"
REPORT = """report_checks -path_delay max -from [all_registers -clock_pins] -to [all_registers -data_pins] -group_path_count 4096 -endpoint_path_count 1 -digits 8 -fields {input_pin} -format full > held.rpt
puts "POLARITY_COMPLETE"
"""
SENSE = {"r": "0", "f": "1", "^": "0", "v": "1", "rise": "0", "fall": "1"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def raw(commit, path):
    require(re.fullmatch("[a-f0-9]{40}", commit), "bad input revision")
    return subprocess.check_output(["git", "show", commit + ":" + path], cwd=ROOT)


def mounts(fetch=False):
    manifest = (SOURCE / "manifest.json").read_bytes()
    require(sha(manifest) == MANIFEST, "timing manifest changed")
    records = {k: json.loads((SOURCE / (k + ".json")).read_bytes()) for k in LABELS}
    commits = [AUDIT] + [x["tree"] for x in records.values()]
    require(
        len(set(commits)) == 9
        and all(re.fullmatch("[0-9a-f]{40}", s) for s in commits),
        "unexpected input commits",
    )
    if fetch:
        subprocess.run(
            ["git", "fetch", "--no-tags", REPOSITORY + ".git", *commits],
            cwd=ROOT,
            check=True,
        )
    require(raw(AUDIT, "manifest.json") == manifest, "timing tree changed")
    signed = json.loads(manifest)["files"]
    for k, r in records.items():
        require(
            r["id"] == k
            and r["physical"] is False
            and r["submission_allowed"] is False,
            "unknown evidence type",
        )
        record_hash = signed[f"audit/experiments/{k}/record.json"]
        require(
            sha((SOURCE / (k + ".json")).read_bytes()) == record_hash,
            "record mismatch " + k,
        )
    return records, signed


def inputs(label, record, signed):
    revision = record["tree"]
    manifest = json.loads(raw(revision, "manifest.json"))
    require(
        manifest["html_url"] == record["run"]
        and record["run"].startswith(REPOSITORY + "/actions/runs/")
        and manifest["conclusion"] == "success",
        "bad implementation provenance",
    )

    def asset(name):
        source = raw(revision, name)
        require(sha(source) == manifest["files"][name], "stale asset " + name)
        return source

    net = asset("submission/" + TOP + ".v")
    require(sha(net) == record["netlist"], "netlist mismatch")
    _, _, groups = state_map(net.decode(), record["registers"] == 400)
    views = {}
    for c in VIEW:
        path = f"audit/experiments/{label}/{c}/held_max.json"
        b = raw(AUDIT, path)
        require(sha(b) == signed[path], "changed timing report")
        views[c] = b
    return net, groups, views, asset


def candidates(report, groups):
    selected = []
    endpoints = set()
    for row in json.loads(report)["checks"]:
        name = row["endpoint"]
        require(
            row["type"] == "check"
            and row["path_type"] == "max"
            and name.endswith("/D")
            and name not in endpoints,
            "bad endpoint report",
        )
        endpoints.add(name)
        group = groups[name[:-2]]
        if group.startswith("capture_") and 2 <= int(group[-2:]) <= 13:
            require(
                groups[row["startpoint"][:-2]] == "launch_" + group[-2:],
                "foreign start",
            )
            selected.append(row)
    require(len(selected) == 96, "missing capture endpoint")
    return selected


def directions(raw_text, paths):
    """Match data pins only. The clock transition is not a data transition."""
    chunks = {}
    # A combinational gate can also have a fourth input named D. Accept
    # only the exact capture flop pins from the matching JSON report.
    eligible = {r["endpoint"] for r in paths}
    require(len(eligible) == len(paths), "repeated JSON endpoint")
    for block in re.split(r"(?m)^Startpoint:\s*", raw_text)[1:]:
        marks = re.findall(r"(?m)\s(\^|v|r|f|rise|fall)\s+(\w+/\w+)\s", block)
        by_pin = [p for _, p in marks]
        dest = [p for p in by_pin if p in eligible]
        if not dest:
            continue
        if len(dest) != 1 or dest[0] in chunks:
            print(block[:4000], dest)
            raise ValueError("duplicate printed capture")
        chunks[dest[0]] = (marks, block)
    output = []
    for path in paths:
        name = path["endpoint"]
        if name not in chunks:
            print(raw_text[:2200])
            raise ValueError("no detailed report for " + name)
        marks, block = chunks[name]
        items = [p["pin"] for p in path["source_path"]]
        pins = [p for _, p in marks]
        start = pins.index(path["startpoint"])
        stop = pins.index(name) + 1
        if pins[start:stop] != items:
            print(items, pins, block[:2800])
            raise ValueError("different pin chain " + name)
        edges = "".join(SENSE[e] for e, p in marks[start:stop])
        require(
            len(edges) == len(items) and edges[::2] == edges[1::2],
            "wire changes polarity",
        )
        output.append(edges[::2])
    return output


def capture(sta, label, record, signed):
    net, groups, views, asset = inputs(label, record, signed)
    spef = asset(f"submission/{TOP}.nom.spef")
    sdc = asset(f"final/sdc/{TOP}.sdc")
    require(sha(spef) == record["spef_sha256"], "parasitic mismatch")
    output = {}
    for c, prior in views.items():
        work = BUILD / label / c
        work.mkdir(parents=True, exist_ok=True)
        lib = CMOS / "lib" / LIB[c].name.replace("sg13g2", "sg13cmos5l")
        library = lib.read_bytes()
        require(sha(library) == record["timing"][c]["library_sha256"], "wrong Liberty")
        for key, data in {
            "chip.v": net,
            "chip.sdc": sdc,
            "chip.spef": spef,
            "cells.lib": library,
            "read.tcl": EXTRA.read_bytes() + b"\n" + REPORT.encode(),
        }.items():
            (work / key).write_bytes(data)
        proc = subprocess.run(
            [sta.resolve(), "-no_init", "-no_splash", "-exit", "read.tcl"],
            check=False,
            cwd=work,
            env={**os.environ, "SV_PHASE": "no"},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=600,
        )
        (work / "sta.log").write_bytes(proc.stdout)
        if (
            proc.returncode
            or b"POLARITY_COMPLETE" not in proc.stdout
            or b"Error:" in proc.stdout
        ):
            print(proc.stdout[-2000:].decode(errors="replace"))
            raise ValueError("timing failed")
        actual = (work / "held_max.json").read_bytes()
        require(actual == prior, "held timing changed " + label + " " + c)
        detailed = (work / "held.rpt").read_bytes()
        bits = directions(detailed.decode(), candidates(prior, groups))
        output[c] = {
            "json_sha256": sha(prior),
            "text_sha256": sha(detailed),
            "edges": bits,
        }
        print("PIN_ORDER_OK", label, c, len(bits), sum(map(len, bits)), sha(prior))
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sta", type=Path, required=True)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    verify()
    records, signed = mounts(a.fetch)
    readings = {k: capture(a.sta, k, r, signed) for k, r in records.items()}
    artifact = formatted(
        {
            "schema": "path-directions-1",
            "manifest_sha256": MANIFEST,
            "inputs": AUDIT,
            "script_sha256": sha(EXTRA.read_bytes() + b"\n" + REPORT.encode()),
            "order": "held_max.json competing captures, one bit per wire, 0 rise 1 fall",
            "cases": readings,
        }
    )
    (BUILD / "polarity.json").write_bytes(artifact)
    print("DIRECTIONS_SHA256", sha(artifact), len(artifact))
    if (HERE / "polarity.json").is_file():
        require((HERE / "polarity.json").read_bytes() == artifact, "directions changed")


if __name__ == "__main__":
    main()
