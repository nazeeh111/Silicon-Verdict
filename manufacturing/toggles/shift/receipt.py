"""Bind each public process receipt to the layout, netlist and complete SPICE graph."""

import argparse
import gzip
import json
from pathlib import Path

from asic.accumulator.study import unpack
from asic.recurrence import archives
from manufacturing.devices import run, schematic
from manufacturing.devices.sources import PNL
from manufacturing.extraction import probe
from manufacturing.flat import graph, network, proof
from manufacturing.loading import collect, rational
from manufacturing.panels import bounds, extract
from manufacturing.records import digest, formatted, require

from .. import sources
from . import gateproof
from . import geometry as g
from . import physical as p

DESIGN = "eb75cef558626d4dc265c0da600f5266f6aab744"
RUNS = {"mixed": "50515091977", "swapped": "50515098017"}
FILES = ["report.json", "east-checks.json", "west-checks.json"]
RAW = ["east.json", "west.json"]
PINS = {
    "mixed": "585ac18b5d712798a0b8be216ba446092f3e857379c45ece9c6b5dd6b6a863fe",
    "swapped": "532358aec7cbd151082a7abcf7a601c512c07be75abdee7b57df9f65cb50fe28",
}
MODEL = {
    "mixed": "0f9a2c0822d089168bd7f81da849a17a263896114212bbb7e2060a7c5a7f51e7",
    "swapped": "4272d80df137b6bd271195cf33b0c6742ee47026a32df4ce667f74a3d27735d3",
}


def prior(mode, inputs):
    data = gzip.decompress((rational.DEST / (mode + ".json.gz")).read_bytes())
    require(digest(data) == rational.PINS[mode], "changed transistor map")
    old = json.loads(data)
    require(
        old["pnl"] == inputs["pnl"]
        and old["layout"] == mode
        and old["physical"] is old["approved"] is False
        and old["networks"]["filler"]["gds"] == inputs["original_fill"],
        "unmatched reference",
    )
    return old


def summary(mode, receipt, docs):
    """No EDA dependency. Check every named operator observation."""
    book = archives.check(receipt, p.STAGE)
    require(
        book["head_sha"] == DESIGN
        and receipt["pin"]["run"] == RUNS[mode]
        and set(book["files"]) == {p.PREFIX + n for n in FILES + RAW},
        "wrong run or file inventory",
    )
    require(
        set(docs) == set(FILES)
        and all(digest(docs[n]) == book["files"][p.PREFIX + n] for n in FILES),
        "unverified report",
    )
    report = json.loads(docs["report.json"])
    inputs = json.loads(g.RECORD.read_bytes())[mode]
    require(
        digest(g.RECORD.read_bytes()) == p.INPUT
        and digest((g.HERE / "plan.md").read_bytes()) == g.PIN
        and report["mode"] == mode
        and report["inputs"] == inputs
        and report["layout_file"] == p.INPUT
        and inputs["plan"] == g.PIN
        and report["tool"] == probe.MAGIC
        and report["pdk"] == list(p.technology.REVISIONS)
        and report["deck"] == run.DECK
        and report["tech"] == probe.PINS
        and digest((probe.HERE / "probe.tcl").read_bytes()) == report["script"]
        and report["decision"] == "HOLD"
        and report["physical"]
        is report["approved"]
        is report["timing_run"]
        is report["integrated"]
        is False,
        "study drift",
    )
    seed = unpack(json.loads((bounds.BASE / mode / "rectangles.json").read_bytes()))
    require(set(report["cases"]) == set(g.SHIFT), "candidate coverage")
    artifacts = {}
    for label, motion in g.SHIFT.items():
        check = json.loads(docs[label + "-checks.json"])
        require(
            check["status"] == report["cases"][label] == p.assess(check), "status drift"
        )
        item = inputs["variants"][label]
        wire = check["network"]
        inv = check["inventory"]
        rules = check["rules"]
        require(
            item["shift_nm"] == motion
            and item["gds"] == wire["gds"] == rules["gds"] == inv["gds_sha256"]
            and inv["pnl_sha256"] == inputs["pnl"]
            and inv["revision"] == report["pdk"][-1]
            and inv["authorization"] is inv["physical"] is False
            and inv["devices_with_multiplicity"] == inputs["devices"]
            and inv["library_sha256"] == schematic.SPICE
            and inv["cdl_sha256"] == schematic.CDL
            and inv["plan"] == schematic.PLAN,
            "mismatched circuit",
        )
        require(
            all(
                v["layout_devices_before_simplification"] > 0
                for v in check["devices"].values()
            )
            and (rules["marker_sha256"] == digest(formatted([])))
            == (rules["markers"] == 0),
            "devices or markers",
        )
        require(set(check["layers"]) == set(seed), "omitted level")
        for level, boxes in seed.items():
            offset = motion if level == "M2" else 0
            coords = [[a + offset, b, c + offset, d] for a, b, c, d in boxes]
            layer = item["layers"][level]
            obs = check["layers"][level]
            require(
                layer["coordinates"] == digest(formatted(coords))
                and obs["coordinates"] == digest(formatted(sorted(coords)))
                and layer["count"] == len(coords)
                and obs["fill"]
                == layer["fill_nm2"]
                == sum((c - a) * (d - b) for a, b, c, d in coords)
                and obs["counted"] == layer["drawn_nm2"] + layer["fill_nm2"],
                "translated area or coordinate mismatch " + level,
            )
        require(
            wire["elements"]["C"] == wire["capacitors"] == sum(wire["signs"].values())
            and wire["elements"]["X"] > 0
            and wire["signs"].get("negative", 0) == 0
            and wire["signs"]["positive"] > 0
            and wire["diagnostics_sha256"] == digest(formatted(check["warnings"]))
            and wire["diagnostic_messages"] == len(check["warnings"]),
            "capacitor or message count",
        )
        artifacts[label] = wire
    return inputs, artifacts, report["cases"]


def stage(mode, commit):
    root = g.HERE / mode
    require(not root.exists(), "already recorded")
    book, raw = archives.seal(RUNS[mode], commit, p.STAGE)
    summary(mode, book, {key: raw[p.PREFIX + key] for key in FILES})
    archives.retain(book, p.STAGE, raw, FILES, prefix=p.PREFIX, root=root)
    print(mode, "seal", digest(formatted(book)), flush=True)


def read(mode):
    root = g.HERE / mode
    record = (root / (p.STAGE + ".json")).read_bytes()
    require(digest(record) == PINS[mode], "unrecognized layout verification")
    book = json.loads(record)
    return book, *summary(mode, book, {key: (root / key).read_bytes() for key in FILES})


def circuit(mode, inputs, drivers):
    """Confirm all mapped device edges without guessing new net names."""
    old = prior(mode, inputs)
    top = g.bare(mode)[0][PNL]
    source, pins, _ = graph.schematic_graph(top, schematic.DEFAULT.read_bytes())
    ref = old["extracted"]
    targets = proof.recover(ref["edges"])
    require(
        source == proof.recover(old["placed"])
        and old["ports"] == pins
        and all(pins[p] == t for t, p in drivers.items()),
        "logic to SPICE mapping",
    )
    graph.verify(source, targets, ref["nets"])
    return source, targets, ref["nets"]


def project(mode, fetch):
    book, inputs, artifacts, status = read(mode)
    require(all(v["control_pass"] for v in status.values()), "LVS gate withheld")
    raw = archives.raw(book, p.STAGE, fetch)
    streams, header = p.input_guard(mode)
    require(inputs == header, "unexpected source change")
    evidence = gateproof.read()
    planes, drivers = gateproof.verify(evidence, mode, fetch, transposed=True)
    left, right, mapping = circuit(mode, inputs, drivers)
    selected = {name: mapping[name] for name in drivers}
    cases = {}
    for label in g.SHIFT:
        meta = artifacts[label]
        require(digest(streams[label]) == meta["gds"], "different GDS")
        packet = raw[p.PREFIX + label + ".json"]
        extract.read_text(packet, meta)
        net = network.Extracted(unpack(json.loads(packet)))
        require(
            net.edges == right
            and net.series == meta["elements"]
            and net.signs == meta["signs"]
            and sum(net.caps.values()) == meta["capacitors"],
            "unexpected extracted network",
        )
        graph.verify(left, net.edges, mapping)
        cases[label] = {
            "spice": meta["text_sha256"],
            "gds": meta["gds"],
            "printed_total": sum(net.load.values()),
            "raw_caps": meta["capacitors"],
            "model": sources.edge_project(selected, net.nodes, net.load),
        }
        print(
            mode,
            label,
            "capacitors",
            meta["capacitors"],
            "fingers",
            sum(net.edges.values()),
            "free vertices",
            len(cases[label]["model"]["floating"]),
            flush=True,
        )
    payload = {
        "layout": mode,
        "plan": g.PIN,
        "evidence": digest(formatted(book)),
        "active": len(drivers),
        "inputs": inputs["bare"],
        "pins": digest(formatted(drivers)),
        "gate_source": gateproof.SOURCE,
        "response": gateproof.gates.key(planes),
        "mos_nodes": len(mapping),
        "fingers": sum(left.values()),
        "eligible": all(v["isolated_pass"] for v in status.values()),
        "cases": cases,
        "physical": False,
        "approved": False,
    }
    return collect.packed(payload)


def model(mode):
    raw = gzip.decompress((g.HERE / mode / "projected.json.gz").read_bytes())
    require(digest(raw) == MODEL[mode], "changed network data")
    data = json.loads(raw)
    receipt, inputs, wires, status = read(mode)
    require(
        data["evidence"] == digest(formatted(receipt))
        and data["plan"] == g.PIN
        and data["inputs"] == inputs["bare"]
        and data["layout"] == mode
        and data["eligible"] is all(v["isolated_pass"] for v in status.values())
        and data["physical"] is data["approved"] is False,
        "inappropriate evidence grade",
    )
    for tag in g.SHIFT:
        require(
            data["cases"][tag]["spice"] == wires[tag]["text_sha256"]
            and data["cases"][tag]["gds"] == wires[tag]["gds"],
            "SPICE pairing",
        )
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=g.LAYOUTS)
    act = parser.add_mutually_exclusive_group()
    act.add_argument("--seal")
    act.add_argument("--build", type=Path)
    parser.add_argument("--fetch", action="store_true")
    opt = parser.parse_args()
    if opt.seal:
        stage(opt.mode, opt.seal)
    elif opt.build:
        require(not opt.build.exists(), "use a new path")
        body = project(opt.mode, opt.fetch)
        decoded = gzip.decompress(body)
        if MODEL:
            require(digest(decoded) == MODEL[opt.mode], "different model")
        opt.build.parent.mkdir(parents=True, exist_ok=True)
        with opt.build.open("xb") as f:
            f.write(body)
        print("Checked", opt.mode, digest(decoded), len(body), "HOLD")
    else:
        print(
            opt.mode,
            "eligible for the isolated comparison",
            model(opt.mode)["eligible"],
            "HOLD",
        )
