"""Run two orders of the same held-command query on each earlier network."""

import argparse
import json
import shutil
import subprocess
from itertools import product
from pathlib import Path

from characterization.library import verify
from characterization.toggle.run import library
from manufacturing.records import digest, formatted, require

from .. import inputs as p
from .. import probe as base
from .. import run, study

HERE = Path(__file__).resolve().parent
PLAN = "b23b22765da24afe4ef49cf0ae5369fa471c394a0e220996d428d3bf0d4a4939"
STAGE = "feedback-ordercheck"
NETWORKS = ("nominal", "default")
VERSIONS = ("image", "instrumented")
ORDERS = ("later", "early")
MODES = ("max", "min")
DEST = p.BUILD / "order-inputs"
OUTPUT = p.REPORT / "order"
HEADER = "2cf398cd68b0c43a6fa2d30a71dacd3bfbf2e789e8d25d1f9c690e75689899e4"


def script(order):
    original = run.FLOW.read_bytes()
    require(
        digest(original) == HEADER and digest((HERE / "plan.md").read_bytes()) == PLAN,
        "different original script or plan",
    )
    if order == "later":
        part = original.decode()
    else:
        require(order == "early", "unknown script")
        lines = original.decode().splitlines()
        start = lines.index("read_spef chip.spef") + 1
        section = lines.index("} else {") + 1
        require(lines[-2:] == ["}", 'puts "REPORTS_COMPLETE"'], "unrecognized Tcl")
        # Keep the exact same two set_case_analysis commands. No timing query
        # runs before them. Ask for the register census after applying them.
        part = (
            "\n".join(lines[:start] + lines[section:-2] + [lines[start], lines[-1]])
            + "\n"
        )
    extra = """foreach kind {max min} {
  report_checks -path_delay $kind -from [all_registers -clock_pins] -to [all_registers -data_pins] -group_path_count 4096 -endpoint_path_count 1 -digits 9 -no_line_splits -format full_clock_expanded > text_$kind.rpt
}
puts "ORDER_COMPLETE"
"""
    return (part + extra).encode()


def identity():
    return {
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "plan": PLAN,
        "original": base.PIN,
        "image": p.IMAGE,
        "sta": study.BINARY,
        "scripts": {k: digest(script(k)) for k in ORDERS},
    }


def inputs(fetch):
    verify()
    data, nets = base.payload(fetch)
    summary = base.provenance(data, nets)
    require(digest(formatted(summary)) == base.PIN, "mismatched baseline")
    DEST.mkdir(parents=True, exist_ok=False)
    for name, body in {**data, **{k + ".spef": nets[k] for k in NETWORKS}}.items():
        (DEST / name).write_bytes(body)
    for c in p.VIEWS:
        buf = library(c).read_bytes()
        require(digest(buf) == summary["libraries"][c], "different library")
        (DEST / (c + ".lib")).write_bytes(buf)
    (DEST / "source.json").write_bytes(formatted(summary))


def execute(version, sta):
    if version == "image":
        require(sta is None, "choose the image binary")
        sta = shutil.which("sta")
        require(
            sta
            and subprocess.check_output([sta, "-version"], text=True).strip()
            == "3.1.0",
            "wrong image",
        )
    else:
        require(
            version == "instrumented"
            and sta
            and digest(sta.read_bytes()) == study.BINARY,
            "previously built timing executable required",
        )
        sta = str(sta.resolve())
    where = p.BUILD / ("order-" + version)
    where.mkdir(exist_ok=False)
    output = OUTPUT / version
    output.mkdir(parents=True, exist_ok=False)
    source = (DEST / "source.json").read_bytes()
    require(digest(source) == base.PIN, "different manifest")
    lock = json.loads(source)
    programs = {}
    for n, c, order in product(NETWORKS, p.VIEWS, ORDERS):
        key = f"{n}-{c}-{order}"
        w = where / key
        w.mkdir()
        for dst, name, sha in [
            ("chip.v", "chip.v", lock["inputs"]["chip.v"]),
            ("chip.sdc", "chip.sdc", lock["inputs"]["chip.sdc"]),
            ("chip.spef", n + ".spef", lock["inputs"][n]),
            ("cells.lib", c + ".lib", lock["libraries"][c]),
        ]:
            buf = (DEST / name).read_bytes()
            require(digest(buf) == sha, "input bytes changed")
            (w / dst).write_bytes(buf)
        (w / "flow.tcl").write_bytes(script(order))
        info = run.execute(
            [sta, "-no_init", "-no_splash", "-exit", "flow.tcl"],
            w,
            "ORDER_COMPLETE",
            SV_PHASE="no",
        )
        require(info["clock_count"] == "REGISTER_CENSUS 400", "register population")
        programs[key] = {**info, "version": version}
        blobs = {}
        for kind in MODES:
            for f in ("held_" + kind + ".json", "text_" + kind + ".rpt"):
                blobs[f] = (w / f).read_bytes()
        run.publish(output, key, run.pack(blobs))
        print(
            version,
            key,
            [(k, len(t)) for k, t in blobs.items()],
            len(info["warnings"]),
            "warnings",
            flush=True,
        )
    run.publish(
        output, "record", dict(**identity(), version=version, programs=programs)
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("task", choices=("setup", *VERSIONS))
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--sta", type=Path)
    opts = cli.parse_args()
    if opts.task == "setup":
        inputs(opts.fetch)
    else:
        execute(opts.task, opts.sta)
