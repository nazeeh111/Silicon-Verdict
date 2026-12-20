"""Recheck the post hoc matched carry repairs against their own frozen exports."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from asic.deployment.delivery import provenance
from characterization.library import verify
from characterization.paired.search import SDF
from manufacturing.records import check, formatted, from_zip, tree

from . import delivery, proof, repair, stage
from .stage import TOP, digest, require

PLAN = "2d866bf0720a20d4b08d16b9af10e4a73d809687e71e7125f32fcb1f6638258d"
RECORDS = delivery.RECORDS / "repair"
PAIRS = {
    "seven": (
        "7e9f85bc034a8f9d923f2333ba0e88954fe9b6a0",
        {"carryseven": "50570234350", "carryflipseven": "50570249031"},
    ),
    "space": (
        "234f6523eeac0e9ded8af43f06f11cd447630281",
        {"carryspace": "50572363858", "carryflipspace": "50572374684"},
    )
}


def pin(mode, revision, run):
    def published(key):
        return subprocess.check_output(
            ["git", "rev-parse", "--verify", f"origin/codex/{key}-{run}"], text=True
        ).strip()

    evidence = published("evidence")
    manifest = subprocess.check_output(["git", "show", evidence + ":manifest.json"])
    return {
        "mode": mode,
        "run": run,
        "revision": revision,
        "kit_tree": published("kit"),
        "evidence": evidence,
        "manifest_sha256": digest(manifest),
    }


def electrical(mode, body, net):
    """Verify every published fanout row instead of inferring from precheck."""
    expected = "fanout440/X 7 8 (VIOLATED)" if mode == "carryflipseven" else None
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
    graph = proof.Network(net)
    kind, out, wires = graph.cells["fanout440"]
    require(
        kind == "sg13cmos5l_buf_1"
        and out == "X"
        and wires == {"A": "lane_0.a[14]", "X": "net440"}
        and graph.registers[graph.drivers[wires["A"]]][0] == 270,
        "wrong fanout node",
    )
    sinks = sorted(
        f"{n}/{p}"
        for n, (_, o, pins) in graph.cells.items()
        for p, v in pins.items()
        if p != o and v == wires["X"]
    )
    require(
        len(sinks) == 7
        and re.findall(r"sg13cmos5l_antennanp\s+(\w+)\s*\(\s*\.A\(net440\)\s*\);", net)
        == ["ANTENNA_9"],
        "load list",
    )
    return {
        "violations": 1,
        "reports": reports,
        "logic": sinks,
        "diode": "ANTENNA_9/A",
        "pin": "fanout440/X",
        "root": "operand[14]",
        "actual": 8,
        "limit": 7,
    }


def inspect(group, mode, identity, fetch=False):
    revision, runs = PAIRS[group]
    require(
        identity["mode"] == mode
        and identity["run"] == runs[mode]
        and identity["revision"] == revision,
        "source or run changed",
    )
    require(
        repair.snapshot() == repair.LOCK.read_bytes()
        and digest(repair.LOCK.read_bytes()) == PLAN,
        "changed intervention",
    )
    old, parameter, value = repair.TRIALS[mode]
    prior = json.loads((delivery.RECORDS / (old + ".json")).read_bytes())
    meta, body, zipped = provenance(
        identity, tree(identity["evidence"], fetch), tree(identity["kit_tree"], fetch)
    )
    kit = from_zip(zipped)
    project = repair.files(mode)
    for name in (
        "src/project.v",
        "src/config.json",
        "docs/info.md",
        "LICENSE",
        "info.yaml",
    ):
        require(kit[name] == project[name].encode(), "different TT input " + name)
    for name, b in body.items():
        if name.startswith("submission/"):
            require(kit["tt_" + name] == b, "different archive output")
    require(
        json.loads(kit["src/config.json"])
        == {**json.loads(stage.files(old)["src/config.json"]), parameter: value},
        "unregistered delta",
    )
    require(
        stage.SIGNATURE.encode() in body["gatelevel/results.xml"],
        "incomplete simulation",
    )
    net = body[f"submission/{TOP}.v"]
    sdc = body[f"final/sdc/{TOP}.sdc"]
    spef = body[f"submission/{TOP}.nom.spef"]
    sdf = {
        k: body[f"final/sdf/nom_{corner}/{TOP}__nom_{corner}.sdf"]
        for k, (corner, _) in SDF.items()
    }
    limits = re.findall(rb"set_max_fanout ([0-9.]+) \[current_design\]", sdc)
    require(
        limits == ([b"7.0000"] if group == "seven" else [b"10.0000"])
        and b"-period 125.0000" in sdc
        and b"set_clock_uncertainty 0.2500" in sdc
        and sdc.count(b"create_clock ") == 1,
        "wrong applied SDC",
    )
    fault = electrical(mode, body, net.decode())
    detail = check(
        meta,
        body,
        gate_count=stage.CASES * 77,
        expected_fanout_faults=fault["violations"],
        gate_trials=stage.CASES,
    )
    require(
        detail["area_um2"] == prior["area_um2"]
        and digest(spef) != prior["spef_sha256"]
        and detail["signal_route_um"] != prior["signal_route_um"],
        "no physical change",
    )
    checked = proof.prove(net.decode(), mode)
    report = {
        **detail,
        "pin": identity,
        "methods": prior["methods"],
        "registers": checked.pop("topology"),
        "relation": checked,
        "schema": "sv-carryline-repair-build-1",
        "mode": mode,
        "prior": old,
        "parameter": parameter,
        "value": value,
        "questions": PLAN,
        "fanout": fault,
        "applied_max_fanout": int(float(limits[0])),
        "gate_result": stage.SIGNATURE,
        "net_sha256": digest(net),
        "kit_sha256": digest(zipped),
        "sdc_sha256": digest(sdc),
        "sdf_sha256": {k: digest(v) for k, v in sdf.items()},
        "decision": "HOLD",
        "approved_for_submission": False,
        "physical": False,
        "electrical_exception": bool(fault["violations"]),
    }
    return report, net, sdc, spef, sdf


def read(group, mode, fetch=False):
    data = (RECORDS / (mode + ".json")).read_bytes()
    batch = inspect(group, mode, json.loads(data)["pin"], fetch)
    require(formatted(batch[0]) == data, "repaired record drift")
    return batch


def run(group, record=False, fetch=False, sta=None):
    verify(fetch)
    revision, runs = PAIRS[group]
    if group == "space":
        require(
            json.loads((RECORDS / "carryflipseven.json").read_bytes())[
                "electrical_exception"
            ]
            is True,
            "placement trigger missing",
        )
    items = {}
    for mode, r in runs.items():
        if record:
            items[mode] = inspect(group, mode, pin(mode, revision, r), fetch)
        else:
            items[mode] = read(group, mode, fetch)
        info = items[mode][0]
        print(
            mode,
            info["fanout"],
            info["relation"]["nodes"],
            info["gate_result"],
            flush=True,
        )
    if record:
        RECORDS.mkdir(exist_ok=True)
        require(
            all(not (RECORDS / (name + ".json")).exists() for name in runs),
            "record exists",
        )
        for name, batch in items.items():
            with (RECORDS / (name + ".json")).open("xb") as stream:
                stream.write(formatted(batch[0]))
    eligible = all(not batch[0]["electrical_exception"] for batch in items.values())
    print("Matched macro checks", eligible, "HOLD for integration and bench review")
    if sta:
        from manufacturing.comparison import CORNERS

        from . import timing

        require(eligible, "not an admissible pair")
        timing.REPORTS.mkdir(parents=True, exist_ok=False)
        for mode, batch in items.items():
            for corner in CORNERS:
                timing.record(mode, batch, corner, sta.resolve())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("group", choices=PAIRS)
    p.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--sta", type=Path)
    run(**vars(p.parse_args()))
