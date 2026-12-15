"""Repeat the fixed 2x2 signed queries on three resistance networks."""

import argparse
import json
from pathlib import Path

from asic.recurrence import archives
from characterization.library import verify
from characterization.toggle.run import library
from manufacturing.records import digest, formatted, require

from ... import screen
from ...period import replay as engine
from ...stored import replay as stored
from .. import check, predict
from . import audit, compare, network, run
from . import inputs as p

PLAN = "34d519c1ee4f8696b5c87d3a4760033857d6bfb4225a0f31124dbcbbea7d45ff"
PIN = "0f7c05eeb5da0bc6a5fbdc857fb9e59051a6f1ee5b563454993aa4ebd88547eb"
TREATMENTS = ("nominal", "default", "scaled")
STAGE = "feedback-resistance"
REPORTS = p.REPORT / "resistance"
REG_FILES = compare.PATHS + compare.TEXT


def roster():
    require(digest((p.HERE / "sensitivity.md").read_bytes()) == PLAN, "scope changed")
    design, key = predict.registered(check.SHAPE)
    _, links, queries = stored.requests(design)
    require(
        key == check.FORECAST and len(links) == 537 and len(queries) == 690,
        "different pulse study",
    )
    return design, links, queries


def payload(fetch):
    initial = audit.replay()
    base, meta = p.material(fetch)
    require(digest(formatted(meta)) == audit.INPUT, "changed layout")
    _, receipt = archives.read(
        audit.STAGE, audit.NAMES, prefix=audit.PREFIX, root=audit.BASE / "initial"
    )
    audit.pin(receipt, audit.STAGE, audit.RECORD, [audit.PREFIX])
    raw = archives.raw(receipt, audit.STAGE, fetch)
    old = run.unpack(json.loads(raw[audit.PREFIX + "bare.json"]))["network.spef"]
    original = base["archive.spef"]
    require(
        all(
            initial["electrical"]["inventories"][name]["raw_sha256"] == digest(buf)
            for name, buf in (("bare", old), ("archive", original))
        )
        and network.stable(old) != network.stable(original),
        "network mismatch",
    )
    networks = {
        "nominal": original,
        "default": old,
        "scaled": network.inspect_spef(original, control=True),
    }
    fixed = {name: base[name] for name in ("chip.v", "chip.sdc")}
    require(len(set(networks.values())) == 3, "missing treatment")
    return fixed, networks


def provenance(fixed, networks):
    design, _, queries = roster()
    implementation = json.loads((check.DEST / "implementation.json").read_bytes())
    require(digest(fixed["chip.v"]) == design["netlist_sha256"], "wrong design")
    return {
        "plan": PLAN,
        "stage": STAGE,
        "forecast": check.FORECAST,
        "inputs": {k: digest(v) for k, v in {**fixed, **networks}.items()},
        "libraries": {
            c: implementation["timing"][c]["library_sha256"] for c in screen.CORNERS
        },
        "tcl_sha256": digest(run.FLOW.read_bytes()),
        "query_sha256": digest(formatted(sorted(queries))),
        "physical": False,
        "approved": False,
        "postfill_signoff": False,
        "decision": "HOLD",
    }


def execute(sta, jobs, fetch):
    verify()
    _, _, queries = roster()
    fixed, networks = payload(fetch)
    lock = provenance(fixed, networks)
    require(digest(formatted(lock)) == PIN, "network or timing inputs changed")
    inputs = {**fixed}
    for c in screen.CORNERS:
        lib = library(c).read_bytes()
        require(digest(lib) == lock["libraries"][c], "different process model")
        inputs[c + ".lib"] = lib
    REPORTS.mkdir(exist_ok=False, parents=True)
    programs = {}
    for name in TREATMENTS:
        folder = p.BUILD / ("pulse-" + name)
        folder.mkdir(exist_ok=False)
        files = {**inputs, "chip.spef": networks[name]}
        for k, v in files.items():
            (folder / k).write_bytes(v)
        for c in screen.CORNERS:
            current = folder / c
            current.mkdir()
            for k in ("chip.spef", "chip.sdc", "chip.v"):
                (current / k).write_bytes(files[k])
            (current / "cells.lib").write_bytes(files[c + ".lib"])
            info = run.execute(
                [str(sta), "-no_init", "-no_splash", "-exit", str(run.FLOW)],
                current,
                "REPORTS_COMPLETE",
                SV_PHASE="no",
            )
            require(info["clock_count"] == "REGISTER_CENSUS 400", "register count")
            info["version"] = "instrumented-opensta"
            programs[name + "/" + c] = info
            run.publish(
                REPORTS,
                name + "-" + c,
                run.pack({k: (current / k).read_bytes() for k in REG_FILES}),
            )
            print(name, c, len(info["warnings"]), "warnings", flush=True)
        paths, results = engine.timing(
            sta, folder, queries, jobs, classify=stored.classify
        )
        require(set(paths) == set(results) == set(queries), "missing query")
        run.publish(REPORTS, name + "-paths", paths)
        run.publish(REPORTS, name + "-results", results)
    run.publish(
        REPORTS,
        "execution",
        {"lock": lock, "programs": programs, "sta_sha256": digest(sta.read_bytes())},
    )
    print(
        "Finished 2070 queries, 14400 full-register endpoint checks. HOLD.", flush=True
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sta", type=Path, required=True)
    ap.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    execute(args.sta.resolve(), args.jobs, args.fetch)
