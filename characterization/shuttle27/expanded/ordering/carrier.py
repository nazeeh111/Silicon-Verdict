"""The two-strip carrier has its own grid file, project count and probes."""

import argparse
import json
from pathlib import Path

from asic.carryspan import delivery
from manufacturing.records import digest, formatted, require

from .. import checker, native, panel
from ..writes import run
from . import project

SELECTION = tuple((a, 2) for a in project.ADDRESS)
WRAPPER = "3b1ccd2efe6347f5d57afd97c40c2c0aa4c2bf2e0be4523a7042845738af5b2b"
SPECS = {
    "carryspan": "fd7936fc80084c96c5e51ec05c65deba5ecd6f6f48aa24a805ff85f55c75adff",
    "carryflipspan": "e96c5a9116d4b788682f1996b1d0392e19dec0cc40779a034db089cc005f76ef",
}


def names(study):
    require(study in project.STUDIES, "unknown carrier")
    return panel.MODES if study == "panel" else project.NAMES


def official(folder):
    tt = native.tool()
    config = (panel.s.CACHE / "mux/cfg" / panel.s.CFG).resolve()
    module_file = (folder / "modules.yaml").resolve()
    device = tt.TinyTapeout(str(config), str(module_file))
    placer = device.placer
    require(
        len(placer.lgrid) == 4 and len(placer.pgrid) == 4, "wrong strip placement count"
    )
    occupied = (native.m.GRID - placer.pgrid_free) - native.m.SYSTEM
    require(occupied == project.strip_sites(), "displaced strips")
    for address in project.ADDRESS:
        key = divmod(address, 32)
        m = placer.lgrid[key]
        require(
            m.name == f"trial{address}"
            and (m.width, m.height) == (1, 2)
            and m.pg_vdd_module == "tt_pg_1v5_ll_2",
            "strip size, name or power gate",
        )
    print("Official strips", sorted(occupied), flush=True)


def strip_spec(name):
    spec = delivery.stage
    info = (spec.HERE / "records" / (name + ".json")).read_bytes()
    require(digest(info) == SPECS[name], "changed strip evidence")
    record = json.loads(info)
    delivery.verify_pin(name, record["pin"])
    require(
        record["decision"] == "HOLD"
        and record["physical"] is False
        and record["approved_for_submission"] is False,
        "approval status",
    )
    locks = spec.LOCK.read_bytes()
    require(digest(locks) == delivery.LOCK, "different strip registration")
    model = json.loads(locks)["inputs"][name]
    require(
        model["methods"]
        == record["methods"]
        == [
            ("default", "neural", "skip8", "stagger")[j]
            for j in project.ROLES[project.NAMES.index(name)]
        ],
        "method assignment",
    )
    return record, model["files"]["src/project.v"]


def build(study, folder, fetch=False, upstream=False):
    if study == "panel":
        meta = panel.build(folder, fetch, upstream)
        checker.assembly(formatted(meta))
        return meta
    require(study == "strips", "study")
    panel.s.restore(fetch)
    files = {
        "modules.yaml": native.modules(SELECTION, width=1),
        "tt_defs.vh": panel.local_defs(),
        "tt_user_module.v": panel.local_slots(SELECTION),
        "probe.svh": panel.probes(project.ADDRESS),
        "rom.vmem": b"".join(b"%02x\n" % (j ^ 165) for j in range(256)),
    }
    require(digest(files["tt_user_module.v"]) == WRAPPER, "unverified strip selector")
    cases = []
    for name, addr in zip(project.NAMES, project.ADDRESS, strict=True):
        record, source = strip_spec(name)
        rtl = delivery.stage.rtl(name).encode()
        gates = panel.routed(name, record["pin"], fetch)
        require(
            digest(rtl) == source and digest(gates) == record["net_sha256"],
            "circuit hash",
        )
        files["rtl-" + name + ".v"] = panel.rename(rtl, addr, "rtl")
        files["gate-" + name + ".v"] = panel.rename(gates, addr, "routed")
        cases.append(
            {
                "name": name,
                "address": addr,
                "shape": [1, 2],
                "methods": record["methods"],
                "source": source,
                "netlist": digest(gates),
                "evidence": record["pin"]["evidence"],
            }
        )
    meta = {
        "cases": cases,
        "grid": panel.s.PIN,
        "selection": project.LOCK,
        "cells": sorted([*p] for p in project.strip_sites()),
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "assigned": False,
        "files": {k: digest(v) for k, v in files.items()},
    }
    folder.mkdir(parents=True, exist_ok=False)
    for key, data in files.items():
        (folder / key).write_bytes(data)
    if upstream:
        official(folder)
        panel.upstream(folder, files)
    (folder / "assembly.json").write_bytes(formatted(meta))
    print("Strip identities", digest(formatted(meta)), flush=True)
    return meta


def harness(study):
    require(
        digest((run.d.ROOT / "probe.sv").read_bytes())
        == "977f0f461cdb7b645be5bf29d3a120cd87f541e7458c4a63b7c808adea026045",
        "changed probe",
    )
    if study == "panel":
        body = run.harness().decode()
        changes = [
            ("pass<5", "pass<2"),
            ("(pass==0 || pass>=3)", "(pass==1)"),
            ("1056 14784 85440", "480 6720 33984"),
        ]
    else:
        require(study == "strips", "study")
        body = run.harness(project.ADDRESS).decode()
        # This is the same header, counter and clock census. Bind the
        # arrays to the actual two projects. Leave the 8-bit I/O unchanged.
        body = body.replace("<8;", "<2;").replace("[0:7]", "[0:1]")
        changes = [
            ("pass<5", "pass<4"),
            ("(pass==0 || pass>=3)", "pass[0]"),
            ("(changed?6:0)", "0"),
            ("changed?96:384", "96"),
            ("((which<6)?8:32)", "16"),
            ("(which<6)?16:32", "16"),
            ("reg [7:0] on;", "reg [1:0] on;"),
            ("reg [7:0] target;", "reg [1:0] target;"),
            ("544 8 WRAP", "544 2 WRAP"),
            ("1056 14784 85440", "384 5376 22272"),
        ]
    changes.append(("nq<0", "nq!=0"))
    for old, new in changes:
        require(
            body.count(old) == (3 if old == "((which<6)?8:32)" else 1),
            "harness template " + old,
        )
        body = body.replace(old, new)
    return body.encode()


def adapter(study, folder):
    if study == "panel":
        return run.adapter((folder / "tt_user_module.v").read_bytes())
    require(study == "strips", "study")
    return run.adapter(
        (folder / "tt_user_module.v").read_bytes(),
        addresses=project.ADDRESS,
        expected=WRAPPER,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    build("strips", args.folder, args.fetch)
    official(args.folder)
    print(digest(harness("strips")), digest(adapter("strips", args.folder)))
