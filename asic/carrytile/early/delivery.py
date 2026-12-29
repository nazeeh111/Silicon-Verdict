"""Bind each direct-tap layout to its first public job, sources and branch graph."""

import argparse
import json
import re
from functools import lru_cache
from pathlib import Path

from asic.carryjoint.placement import locate
from manufacturing.records import digest, formatted, require

from .. import proof as gates
from ..bypass.design import write
from ..encoded.layout import collect, wires
from ..encoded.layout import delivery as base
from . import forecast, hosts, mapping, proof, stage

HERE = stage.HERE
STORE = HERE / "records"
RUNS = {
    "carrytile-b112": 52498978118,
    "carryfliptile-b112": 52498988651,
    "carrytile-b108": 52498997529,
    "carryfliptile-b108": 52499010030,
}
REGISTER = "7d944648c3131c15b9700261223be6b869ed31bdfb00ddeff4246b2c7910001e"
INDEX = HERE / "artifacts.json"
FREEZE = hosts.REV
NET = base.NET
GDS = base.GDS
SDC = base.SDC
SPEF = base.SPEF


@lru_cache(maxsize=1)
def project_set():
    require(
        digest(stage.LOCK.read_bytes()) == REGISTER
        and set(RUNS) == set(forecast.MODES)
        and len(set(RUNS.values())) == 4,
        "changed project registry",
    )
    return stage.verify()


def audit_sources(mode, files):
    spec = project_set()[mode]
    require(
        all(digest(files[k]) == spec["files"][k] for k in base.SOURCE),
        "different source or design",
    )
    return spec


def public(files):
    require(files.keys() == base.inventory(), "packet members")
    for key, body in files.items():
        if b"/home/" in body:
            require(
                key in ("precheck/drc_sg13cmos5l.xml", "submission/resolved.json")
                and b"/home/" not in body.replace(b"/home/runner/", b""),
                "unexpected host data",
            )
        require(
            not re.search(
                rb"/Users/|/private/var/|/var/folders/|github_pat_|ghp_[A-Za-z0-9]|sk-proj-|BEGIN PRIVATE KEY|TOKEN=[a-zA-Z0-9]",
                body,
            ),
            "unexpected private path or content",
        )


def capture(mode, folder=STORE, *, fetch=False):
    stage.split(mode)
    path = folder / mode
    data = path / "delivery.tar.xz"
    record = path / "capture.json"
    if fetch and not (data.exists() or record.exists()):
        meta, files = collect.read_run(mode, RUNS[mode], FREEZE, FREEZE, audit_sources)
        public(files)
        raw = base.archive(files)
        require(base.recover(raw) == files, "bad local packet")
        note = {
            "schema": "sv-direct-raw-1",
            "run_data": meta,
            "archive_sha256": digest(raw),
            "decision": "HOLD",
            "approved": False,
            "physical": False,
            "measurements": 0,
            "evidence": "isolated_macro",
        }
        write(path, {data.name: raw, record.name: formatted(note)})
    raw = data.read_bytes()
    note = json.loads(record.read_bytes())
    meta = note["run_data"]
    require(
        formatted(note) == record.read_bytes()
        and note["decision"] == "HOLD"
        and note["approved"] is note["physical"] is False
        and note["measurements"] == 0
        and note["evidence"] == "isolated_macro"
        and note["schema"] == "sv-direct-raw-1"
        and digest(raw) == note["archive_sha256"]
        and meta["mode"] == mode
        and meta["run"] == RUNS[mode]
        and meta["sha"] == meta["freeze"] == FREEZE,
        "wrong capture identity",
    )
    files = base.recover(raw)
    public(files)
    audit_sources(mode, files)
    return files, meta, digest(raw)


def receipt(mode, files, meta, blob, *, prove=True):
    _, pick = stage.split(mode)
    spec = audit_sources(mode, files)
    require(
        meta["run"] == RUNS[mode]
        and meta["sha"] == FREEZE
        and spec["direct_bypass_stage"] == pick,
        "unregistered delivery",
    )
    decision, sdf, density, metrics = base.physical_checks(mode, files, meta, FREEZE)
    net = files[NET]
    require(net != mapping.recover(mode)[0], "pre-route netlist")
    logical = wires.logical(net, 8)
    if prove:
        topology, check = proof.validate(logical, mode)
        decision["proof"] = check
    else:
        topology = proof.topology(gates.Network(logical.decode("ascii")), pick)
    coords = locate(files[base.DEF], net, topology, spec["methods"])
    decision.update(
        {
            "schema": "sv-direct-route-1",
            "evidence": "isolated_macro",
            "approved": False,
            "decision": "HOLD",
            "measurements": 0,
            "physical": False,
            "qualified_for_hardware": False,
            "run_data": meta,
            "files": {k: digest(raw) for k, raw in files.items()},
            "archive_sha256": blob,
            "net_sha256": digest(net),
            "placement": density,
            "locations": coords,
            "registers": topology,
            "methods": spec["methods"],
            "sdf_counts": sdf,
            "clock_ps": 125000,
            "uncertainty_ps": 250,
            "checks": stage.original.SIGNATURE,
            "counts": {
                k: metrics[k]
                for k in (
                    "design__instance__count__stdcell",
                    "design__instance__area__stdcell",
                    "design__instance__utilization",
                    "design__instance__count",
                    "design__instance__area",
                )
                if k in metrics
            },
        }
    )
    return decision


def package(mode, folder=STORE, *, prove=False, fetch=False, create=False):
    files, meta, h = capture(mode, folder, fetch=fetch)
    path = folder / mode / "delivery.json"
    require(not create or prove, "a new record requires logic verification")
    doc = receipt(mode, files, meta, h, prove=prove)
    if create:
        write(path.parent, {path.name: formatted(doc)})
    if not prove:
        doc["proof"] = json.loads(path.read_bytes())["proof"]
    require(
        path.read_bytes() == formatted(doc)
        and doc["proof"]["topology_sha256"] == digest(formatted(doc["registers"]))
        and doc["proof"]["substitute_logic_equal"] is True
        and doc["proof"]["substitute_route_rejected"] is True
        and doc["proof"]["substitute_stage"] + 1 == stage.split(mode)[1]
        and doc["proof"]["free_bits"] == 161
        and doc["proof"]["next_bits"] == 142
        and doc["proof"]["outputs"] == 24
        and len(doc["proof"]["counterexamples"]) == 4,
        "changed layout record",
    )
    return doc, files[NET], files[SDC], files[SPEF]


def index(folder=STORE):
    rows = {}
    for mode in RUNS:
        node = folder / mode
        rows[mode] = {
            name: digest((node / name).read_bytes())
            for name in ("capture.json", "delivery.json", "delivery.tar.xz")
        }
    require(len({v["delivery.tar.xz"] for v in rows.values()}) == 4, "duplicate packet")
    return formatted(
        {
            "schema": "sv-direct-index-1",
            "freeze": FREEZE,
            "branch": "main",
            "registration": REGISTER,
            "runs": RUNS,
            "records": rows,
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "measurements": 0,
        }
    )


def verify():
    require(INDEX.read_bytes() == index(), "archive identity")
    return project_set()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=RUNS)
    cli.add_argument(
        "--out",
        type=Path,
        help="write checked receipts to a new folder or verify existing ones",
    )
    cli.add_argument(
        "--fetch", action="store_true", help="read only the registered first builds"
    )
    cli.add_argument(
        "--index", action="store_true", help="record the four checked filesets"
    )
    cli.add_argument(
        "--full", action="store_true", help="repeat the all-state Boolean proof"
    )
    args = cli.parse_args()
    require(not args.fetch or args.out is not None, "choose a capture folder")
    require(
        not args.index or (not args.mode and not args.out and args.full),
        "recheck all before indexing",
    )
    folder = args.out or STORE
    for k in RUNS if not args.mode else [args.mode]:
        doc, *_ = package(
            k,
            folder,
            prove=args.full or bool(args.out),
            fetch=args.fetch,
            create=bool(args.out),
        )
        print(
            k,
            doc["commit"],
            doc["gds_sha256"],
            doc["setup_slack_ns"],
            doc["hold_slack_ns"],
            doc["locations"].keys(),
            "HOLD",
            flush=True,
        )
    if args.index:
        write(HERE, {INDEX.name: index()})
    if not args.mode and not args.out:
        verify()
