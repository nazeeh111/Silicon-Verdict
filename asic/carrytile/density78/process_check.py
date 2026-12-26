"""Verify both detached proposals including failures and all extraction controls."""

import argparse
import json
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

from asic.recurrence import archives
from characterization.library import verify
from characterization.shuttle27 import process, technology
from manufacturing import dsp_pex
from manufacturing.density import combine, place
from manufacturing.devices import drc, run, schematic
from manufacturing.devices.sources import GATES, GDS, PNL
from manufacturing.extraction import probe
from manufacturing.panels import extract
from manufacturing.panels.full_setback import patches
from manufacturing.panels.tile_edge import transfer
from manufacturing.records import TOP, digest, formatted, require

from . import carrier, delivery

SOURCE = "0413a49952334fa73518e7330d13671cfd00e821"
PINS = {
    "carrybase": {
        "run": "51947292947",
        "commit": "ab768422424f98c9c3609ef995ff251756fc6407",
        "manifest_sha256": "c42afcbbda9a92b163b7e2d02821e6b7ebfbffaaf5ec9b61b18e447e6f44ce22",
    },
    "carryflipbase": {
        "run": "51947323809",
        "commit": "7375d343b47621bf400ff2effd320d4667fb2e9e",
        "manifest_sha256": "b0b5a4ebd7e25bae404c3dcd419ea70ef970a25190738174758d4322b37bdac5",
    },
}
NAMES = {
    "selection",
    "comparison",
    "bare-checks",
    "filler-checks",
    "bare",
    "filler",
    "drawing",
}
LIMIT = carrier.LIMIT


def load(pair, mode, pin, revision):
    folder = pair.stage.HERE / "records/process" / mode
    receipt = json.loads((folder / "receipt.json").read_bytes())
    header = archives.check(receipt, transfer.JOB)
    names = {k: transfer.PREFIX + k + ".json" for k in NAMES}
    files = header["files"]
    require(
        receipt["pin"] == pin
        and digest(formatted(header)) == pin["manifest_sha256"]
        and header["head_sha"] == revision
        and set(files) == set(names.values()),
        "process source",
    )

    def get(k):
        v = zlib.decompress((folder / (k + ".json.z")).read_bytes())
        require(digest(v) == files[names[k]], "changed process result")
        return json.loads(v)

    doc = get("comparison")
    sel = get("selection")
    for key in process.KINDS:
        require(
            digest(formatted(doc["layouts"][key])) == files[names[key + "-checks"]],
            "layout record changed",
        )
    return receipt, doc, sel


def endpoint(sel):
    layers = sel["copy"]["layers"]
    original = sel["original"]
    require(
        (original["width_nm"], original["height_nm"]) == (carrier.W, carrier.H)
        and set(layers) == set(place.LEVELS) == set(sel["levels"]),
        "outline or layers",
    )
    for k, r in layers.items():
        shapes = sel["levels"][k]
        require(
            r["count"] == len(shapes)
            and r["rectangles_sha256"] == digest(formatted(sorted(shapes)))
            and r["total_nm2"] == original["metals_nm2"][k] + combine.measure(shapes),
            "changed polygons",
        )
    m = layers["M2"]
    record = m["trace"]
    first = m["first"]
    area = original["metals_nm2"]["M2"]
    total = first["total_nm2"]
    head = first["rectangles_sha256"]
    require(
        LIMIT == 10961425440
        and m["threshold_nm2"] == LIMIT
        and m["edge_nm"] == 420
        and m["policy"] == first["policy"] == "combined"
        and len(first["per_scan_nm2"]) == 26
        and len(m["strict_nm2"]) == 2
        and head == record["start"],
        "changed constraints",
    )
    combine.verify(list(map(tuple, sel["levels"]["M2"])), [], carrier.W, carrier.H)
    line = record["line"]
    require(len(line) == (8 if total < LIMIT else 0), "missed or unnecessary line step")
    for idx, (cycle, direction, _, count, filled, new) in enumerate(line):
        require(
            count > 0
            and new == area + filled
            and new >= total
            and (cycle, direction) == divmod(idx, 2),
            "line sequence",
        )
        total = new
    if line:
        head = record["after_line"]
    operations = record["patches"]
    require(len(operations) <= len(patches.MENU), "outside menu")
    for i, item in enumerate(operations):
        n, d, pad, _, style = patches.MENU[i]
        (phase,) = item["passes"]
        require(
            total < LIMIT
            and head == item["initial"]
            and phase["arguments_nm"] == [5 * d, 5 * pad, n, style],
            "late or wrong patch",
        )
        gains = [x[0] for x in phase["moves"]]
        require(
            all(x > 0 for x in gains)
            and total + sum(gains) == area + phase["fill_nm2"],
            "non-improving patch",
        )
        total += sum(gains)
        head = item["final"]
    require(
        (total >= LIMIT or len(operations) == len(patches.MENU))
        and (total >= LIMIT) is m["reached"]
        and total == m["total_nm2"]
        and head == m["rectangles_sha256"],
        "early stop or changed total",
    )
    return total


def validate(doc, sel, pair, mode):
    stage = pair.stage
    delivery_record = zlib.decompress(
        (stage.HERE / "records" / (mode + "-delivery.json.z")).read_bytes()
    )
    built = json.loads(delivery_record)
    tags = doc["streams"]
    require(
        doc["schema"] == f"sv-{stage.TARGET}-process-v1"
        and sel["schema"] == f"sv-{stage.TARGET}-fill-v1"
        and doc["selection"] == digest(formatted(sel))
        and doc["delivery"] == digest(delivery_record)
        and doc["source"] == built["pin"] == pair.PINS[mode]
        and tags == sel["streams"]
        and set(tags) == set(doc["networks"]) == {"bare", "filler", "drawing"}
        and len(set(tags.values())) == 3
        and doc["top"] == TOP
        and set(doc["layouts"]) == set(process.KINDS)
        and tags["bare"] == built["gds_sha256"] == sel["copy"]["original"]
        and tags["filler"] == sel["copy"]["diagnostic"]
        and built["net_sha256"] == doc["netlists"][GATES],
        "selection identity",
    )
    for item in (doc, sel):
        require(
            item["mode"] == mode
            and item["plan"] == stage.PLAN
            and item["inputs"] == pair.LOCK
            and item["approved"] is item["integrated"] is item["physical"] is False
            and item["decision"] == "HOLD",
            "evidence type",
        )
    require(
        doc["technology"] == technology.PIN
        and tuple(doc["revisions"]) == technology.REVISIONS
        and doc["klayout"] == run.TOOL
        and doc["lvs_deck"] == run.DECK
        and doc["magic"] == probe.MAGIC
        and doc["technology_scripts"] == probe.PINS
        and doc["probe"] == digest((probe.HERE / "probe.tcl").read_bytes()),
        "process revision",
    )
    total = endpoint(sel)
    reference = doc["layouts"]["bare"]["inventory"]
    for key, v in doc["layouts"].items():
        ref = v["inventory"]
        require(
            ref == {**reference, "gds_sha256": tags[key]}
            and ref["pnl_sha256"] == doc["netlists"][PNL]
            and ref["instances"]
            == sum(ref["by_type"].values())
            == built["placement"]["total_components"]
            and ref["revision"] == technology.REVISIONS[1]
            and ref["library_sha256"] == schematic.SPICE
            and ref["cdl_sha256"] == schematic.CDL
            and ref["physical"] is ref["authorization"] is False,
            "unmatched schematic",
        )
        tests = v["devices"]
        require(
            set(tests) == set(schematic.FAULTS)
            and all(
                row["layout_devices_before_simplification"] > 0
                and row["match"] is (k == "reference")
                for k, row in tests.items()
            ),
            "fault control",
        )
        r = v["drc"]
        require(
            set(r) == set(process.DRC_KEYS)
            and r["gds"] == tags[key]
            and r["tool"] == run.TOOL
            and r["runner"] == drc.RUNNER
            and r["main_deck"] == drc.MAIN
            and r["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
            and r["markers"] == sum(sum(x.values()) for x in r["violations"].values())
            and r["markers_present"] is bool(r["markers"])
            and r["runner_exit"] == int(bool(r["markers"])),
            "incomplete deck",
        )
    for key, net in doc["networks"].items():
        require(
            net["gds"] == tags[key]
            and net["capacitors"]
            == net["elements"]["C"]
            == sum(net["signs"].values())
            > 0,
            "extraction inventory",
        )
    return total


def check(pair, pins, revision, raw=False, fetch=False, solve=False):
    require(raw or not (fetch or solve), "--raw needed")
    if raw:
        verify(fetch)
    for mode in pair.stage.MODES:
        receipt, doc, sel = load(pair, mode, pins[mode], revision)
        total = validate(doc, sel, pair, mode)
        if raw:
            inputs = archives.raw(receipt, transfer.JOB, fetch)
            _, files = pair.inspect(mode, fetch)
            require(
                doc["netlists"] == {k: digest(files[k]) for k in (PNL, GATES)},
                "wrong pair",
            )
            reconstructed = carrier.restore(sel, files[GDS])
            if solve:
                with TemporaryDirectory() as root:
                    fresh, streams = carrier.placement(
                        mode, files[GDS], Path(root), pair=pair
                    )
                require(
                    formatted(fresh) == formatted(sel) and reconstructed == streams,
                    "different search result",
                )
            caps = {
                k: extract.read_text(inputs[transfer.PREFIX + k + ".json"], v)
                for k, v in doc["networks"].items()
            }
            require(
                dsp_pex.scores(caps) == doc["spelling"]
                and extract.quantify(caps) == doc["numeric"],
                "different extracted totals",
            )
        print(
            mode,
            total - LIMIT,
            "nm2 vs target",
            doc["layouts"]["filler"]["drc"]["violations"],
            {k: v["sum_fF"] for k, v in doc["numeric"].items()},
            "HOLD",
            flush=True,
        )


def main(pair, pins, revision):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument(
        "--solve",
        action="store_true",
        help="rerun the geometry solvers with C++17 and KLayout",
    )
    check(pair, pins, revision, **vars(p.parse_args()))


if __name__ == "__main__":
    main(delivery, PINS, SOURCE)
