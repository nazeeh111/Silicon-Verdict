"""Authenticate both repeated layouts and reconstruct the pre-submission files."""

import argparse
import json
import re
from pathlib import Path

from asic.carryline import proof
from asic.carryspan.delivery import isolated
from characterization.library import verify
from characterization.paired.search import SDF
from manufacturing.records import formatted, tree

from . import stage
from .placement import locate
from .stage import HERE, TOP, digest, require

SOURCE = "36b5d29dae16a82219d895a305a62fa3e1816c6b"
LOCK = "f24b55d32c451d8684c9865141117f8c3742ba06eb7afbb09175ad56e567ad48"
RETRY = "4789b43cbaf640f4e30659c5b27212ad62cdf56e"
PINS = {
    "carryjoint": {
        "mode": "carryjoint",
        "run": "50631351008",
        "revision": "36b5d29dae16a82219d895a305a62fa3e1816c6b",
        "kit_tree": "cdfb05ac9b8ba8c10a151b38548998c42adde7d9",
        "evidence": "2788ba02daf5d89fc22315208354a23bacce3b17",
        "manifest_sha256": "a0de383d3a4e49e08b993e1fd1a4d60c1f3edc00746a235a7a8aaaf9c7969862",
    },
    "carryflipjoint": {
        "mode": "carryflipjoint",
        "run": "50631355039",
        "revision": "36b5d29dae16a82219d895a305a62fa3e1816c6b",
        "kit_tree": "1e5d3f9f9c078780cb42bb01a173ff619cebb06d",
        "evidence": "39e9f6f419a5535df77c92f81ece816018c460f4",
        "manifest_sha256": "baa04cdedb8ee936c795dd23288ec1cd5f4b65f4ef3a74b5e4e64b7c675cbde5",
    },
    "carryjoint60": {
        "mode": "carryjoint60",
        "run": "50633816792",
        "revision": "4789b43cbaf640f4e30659c5b27212ad62cdf56e",
        "kit_tree": "783f5b8f0befd701c636dbb77697d4c87ca4080c",
        "evidence": "9447b0f6a4914e8bf3e7b912862aad30f372b2bd",
        "manifest_sha256": "a735577398fa02ccdb05f0f92d04d0f608b1d635abf5ad419ad4a546ad347e2b",
    },
    "carryflipjoint60": {
        "mode": "carryflipjoint60",
        "run": "50633827537",
        "revision": "4789b43cbaf640f4e30659c5b27212ad62cdf56e",
        "kit_tree": "9e2fe39b4e32fb270388579ae597b1bf06077276",
        "evidence": "14d92c28ede5d4d8d20a52c93d713817ac6831d4",
        "manifest_sha256": "232fab038f0cc9ce0cfa5c540744b4d94d8d8384be695562f0df71c0be7f1d1e",
    },
}
RUNS = {mode: v["run"] for mode, v in PINS.items()}
RECORDS = HERE / "records"


def electrical(mode, body):
    """Reconstruct every reported excess load from the archived netlist."""
    net = body["submission/" + TOP + ".v"].decode()
    expected = "fanout330/X 8 9 (VIOLATED)" if mode == "carryflipjoint" else None
    reports = {}
    for corner, (label, _) in SDF.items():
        text = body[f"reports/55-openroad-stapostpnr/nom_{label}/checks.rpt"].decode()
        rows = (
            []
            if "max fanout\n" not in text
            else [
                " ".join(s.split())
                for s in text.split("max fanout\n", 1)[1]
                .split("===", 1)[0]
                .splitlines()
                if "VIOLATED" in s
            ]
        )
        require(
            rows == ([expected] if expected else []),
            "unrecognized fanout " + repr(rows),
        )
        reports[corner] = rows
    if not expected:
        return {"violations": 0, "reports": reports}
    from asic.offset.proof import LIB

    require(
        re.findall(r"default_max_fanout\s*:\s*([\d.]+)\s*;", LIB.read_text()) == ["8"],
        "Liberty fanout limit",
    )
    graph = proof.Network(net)
    kind, out, wires = graph.cells["fanout330"]
    require(
        kind == "sg13cmos5l_buf_1"
        and out == "X"
        and wires == {"A": "lane_0.a[5]", "X": "net330"}
        and graph.registers[graph.drivers[wires["A"]]][0] == 261,
        "wrong fanout node",
    )
    sinks = sorted(
        f"{n}/{p}"
        for n, (_, o, pins) in graph.cells.items()
        for p, v in pins.items()
        if p != o and v == wires["X"]
    )
    require(
        len(sinks) == 8
        and re.findall(r"sg13cmos5l_antennanp\s+(\w+)\s*\(\s*\.A\(net330\)\s*\);", net)
        == ["ANTENNA_12"],
        "load list",
    )
    return {
        "violations": 1,
        "reports": reports,
        "logic": sinks,
        "diode": "ANTENNA_12/A",
        "pin": "fanout330/X",
        "root": "operand[5]",
        "actual": 9,
        "limit": 8,
    }


def verify_pin(mode, pin):
    require(
        pin == PINS[mode]
        and pin["mode"] == mode
        and pin["revision"] == (RETRY if mode.endswith("60") else SOURCE),
        "archive identity",
    )


def inspect(mode, fetch=False):
    from .logic import prove

    pin = PINS[mode]
    verify_pin(mode, pin)
    batch, files = isolated(
        mode, pin, fetch, stage, LOCK, prove, fault_check=electrical
    )
    report, net, *_ = batch
    report["mode"] = mode
    report["applied_max_fanout"] = 10
    report["placement"] = locate(
        files["final/def/" + TOP + ".def"], net, report["registers"], report["methods"]
    )
    return batch


def read(mode, fetch=False):
    batch = inspect(mode, fetch)
    require(
        formatted(batch[0]) == (RECORDS / (mode + ".json")).read_bytes(),
        "changed delivery",
    )
    return batch


def gates(mode, fetch=False):
    """Take just the netlist for clients that immediately prove its semantics."""
    doc = json.loads((RECORDS / (mode + ".json")).read_bytes())
    pin = doc["pin"]
    verify_pin(mode, pin)
    data = tree(pin["evidence"], fetch)
    raw = data["manifest.json"]
    name = "submission/" + TOP + ".v"
    blob = data[name]
    require(
        digest(raw) == pin["manifest_sha256"]
        and digest(blob) == json.loads(raw)["files"][name] == doc["net_sha256"],
        "gate identity",
    )
    return blob


def pair(density):
    require(density in ("60", "64"), "unknown density")
    return stage.MODES[:2] if density == "64" else stage.MODES[2:]


def bind(density):
    modes = pair(density)
    outputs = {}
    for mode in modes:
        doc, *_ = inspect(mode)
        print(
            mode,
            doc["gds_sha256"],
            doc["registers"]["repair_delays"],
            doc["sdf_records"],
            flush=True,
        )
        outputs[mode] = formatted(doc)
    RECORDS.mkdir(exist_ok=True)
    require(not any((RECORDS / (m + ".json")).exists() for m in modes), "records exist")
    for mode, body in outputs.items():
        with (RECORDS / (mode + ".json")).open("xb") as handle:
            handle.write(body)


def extract(mode, folder, fetch=False):
    info = json.loads((RECORDS / (mode + ".json")).read_bytes())
    verify_pin(mode, info["pin"])
    project = stage.files(mode)
    require(digest(stage.manifest()) == LOCK, "changed sources")
    blob = tree(info["pin"]["kit_tree"], fetch)["tt_submission.zip"]
    require(digest(blob) == info["kit_sha256"], "archive identity")
    folder.mkdir(exist_ok=False, parents=True)
    with (folder / "tt_submission.zip").open("xb") as out:
        out.write(blob)
    for name, value in project.items():
        path = folder / "project" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(value.encode())
    (folder / "TRACE-LICENSE").write_bytes(
        (stage.wide.UPSTREAM / "upstream/LICENSE").read_bytes()
    )
    (folder / "review.json").write_bytes(formatted(info))
    print("HOLD", mode, "review material only", digest(blob))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--bind", action="store_true", help=argparse.SUPPRESS)
    action.add_argument(
        "--extract", type=Path, help="restore all inspection inputs in a new folder"
    )
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--density", choices=("64", "60"))
    args = cli.parse_args()
    verify(args.fetch)
    if args.bind:
        bind(args.density or "64")
        raise SystemExit(0)
    if args.extract:
        require(not args.extract.exists(), "directory exists")
    for name in pair(args.density) if args.density else RUNS:
        read(name, args.fetch)
        if args.extract:
            extract(name, args.extract / name)
    print("Verified both repeated layouts, including full state equivalence. HOLD.")
