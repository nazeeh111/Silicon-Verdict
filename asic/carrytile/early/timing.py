"""Run or audit the fixed query set on both bypass depths with original clocks."""

import argparse
import json
import subprocess
from itertools import product
from pathlib import Path

from asic.carryspan import timing
from manufacturing.records import digest, formatted, require

from ..bypass import direction_audit as audit
from ..bypass import directional as sign
from ..bypass.design import write
from ..encoded import libraries
from ..encoded.layout import analyze, capture, switches
from . import delivery, forecast, stage

KEYS = tuple(product(forecast.MODES, forecast.CORNERS))


def identity(mode, corner, doc, table, body):
    require(
        (mode, corner) in KEYS
        and doc["run_data"]["mode"] == mode
        and doc["registers"]["direct_bypass_stage"] == stage.split(mode)[1]
        and doc["run_data"]["sha"] == delivery.FREEZE,
        "query does not match registration",
    )
    return {
        "schema": "sv-direct-paths-1",
        "mode": mode,
        "corner": corner,
        "run": doc["run_data"]["run"],
        "evidence": "extracted_static_timing",
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "measurements": 0,
        "delivery_sha256": digest(formatted(doc)),
        "freeze": delivery.FREEZE,
        "tool": audit.TOOL,
        "argv": ["-no_init", "-no_splash", "-exit", "check.tcl"],
        "library_sha256": sign.lib_hash(corner),
        "program_sha256": capture.commands(doc),
        "reports": table,
        "archive_sha256": digest(body),
    }


def check(mode, corner, doc, root):
    name = mode + "-" + corner
    raw = (root / (name + ".json")).read_bytes()
    body = (root / (name + ".xz")).read_bytes()
    table = json.loads(raw)["reports"]
    require(
        raw == formatted(identity(mode, corner, doc, table, body)),
        "different report manifest",
    )
    return capture.decode(table, body)


def inspect(mode, doc, replies):
    """Keep sign and control details, plus the exact per-bit bypass timings."""
    _, depth = stage.split(mode)
    base, checks = analyze.check_views(doc, replies, direct_bypass=depth)
    require(
        not checks["missing"]
        and len(base) == 256
        and checks["unrestricted"]["control_fs"] > 0,
        "incomplete endpoints",
    )
    require(switches.verify_separable(replies) == 224, "arithmetic view dependence")
    a, b, lanes = switches.pairs(doc, replies)
    require(
        set(base) == set(a) == set(b) and all(base[k] == a[k] for k in base),
        "changed primary paths",
    )
    bypass = {}
    for mask in range(4):
        payload = timing.directed(
            replies["bypass", mask], doc["registers"], "bypass", direct_bypass=depth
        )
        for c, edge in enumerate(("rise", "fall")):
            rows = payload[edge]
            require(
                all(r["branch_fs"] is None for r in rows)
                and [x["period_fs"] for x in rows[64:]] == checks["taps_fs"][edge]
                and all(int(row["end_direction"]) == c for row in rows[64:])
                and not checks["bypass"][mask][edge]["contrary"],
                "wrong direct source, direction or reference",
            )
            bypass[mask, c] = tuple(p["period_fs"] for p in rows[:64])
    return lanes, bypass, checks


def one(sta, folder, mode, corner, group):
    doc = group[0]
    verify_tool(sta)
    require(
        digest(timing.library(corner).read_bytes()) == sign.lib_hash(corner),
        "changed liberty",
    )
    sources, table = capture.gather(sta, group, corner)
    require(
        digest(timing.library(corner).read_bytes()) == sign.lib_hash(corner),
        "changed liberty",
    )
    body = capture.encode(sources)
    metadata = identity(mode, corner, doc, table, body)
    key = mode + "-" + corner
    write(folder, {key + ".json": formatted(metadata), key + ".xz": body})
    replies = check(mode, corner, doc, folder)
    require(
        all(
            {n: digest(b) for n, b in outputs.items()} == table[capture.name(*selector)]
            for selector, outputs in replies.items()
        ),
        "different saved query",
    )
    verify_tool(sta)
    print(
        key,
        len(replies),
        "views",
        len(body),
        "bytes",
        metadata["archive_sha256"],
        flush=True,
    )


def verify_tool(sta):
    info = {
        "version": subprocess.check_output(
            [sta, "-version"], text=True, timeout=45
        ).strip(),
        "sha256": digest(sta.read_bytes()),
    }
    require(info == audit.TOOL, "different transition-instrumented OpenSTA")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sta", type=Path, required=True)
    cli.add_argument("--libraries", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    require(
        not args.out.exists() and args.out.absolute() == args.out.resolve(),
        "use fresh report path",
    )
    binary = args.sta.resolve(strict=True)
    verify_tool(binary)
    delivery.verify()
    libraries.prepare(args.libraries)
    for mode in forecast.MODES:
        group = delivery.package(mode, prove=True)
        for t in forecast.CORNERS:
            one(binary, args.out, mode, t, group)
