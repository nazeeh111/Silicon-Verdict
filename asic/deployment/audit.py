"""Match both integrated assignments to the recorded projects and timing archives."""

import argparse
import csv
import io
import json
import re

from asic.accumulator import devices
from asic.accumulator.study import unpack
from asic.recurrence import archives
from characterization.library import verify
from manufacturing.records import digest, formatted, require

from . import contrast, delivery, forecast, history, stage, testbench, witness
from . import panel as p

PINS = {
    "exchange": "b346cdba001154171a49c39d95e4d194426405c154cefe1913b807e0be93506e",
    "base": "21e5deaf96d7acdafdff0b6191e993b300e132df3051fb0e5b73d7290f0b5fae",
}
PREFIX = "audit/deployment/verification/"
FILES = ("paths.csv", "study.json", "views.json")
REGISTRY = p.RECORDS / "comparison.json"
DECISIONS = p.RECORDS / "changes.csv"


def condition(side, doc, design, test):
    expected = {str(k): v for k, v in p.assignments(doc["arms"], side).items()}
    require(
        test["assembly"] == expected
        and test["schema"] == "sv-assignment-verification-1"
        and test["evidence"] == "integrated_setup_estimates"
        and test["side"] == side
        and test["approved"]
        is test["physical"]
        is design["physical"]
        is design["approved_for_submission"]
        is False
        and test["plan"] == p.PLAN
        and test["freeze"] == p.hashfile(forecast.FORECAST)
        and test["layout_data"] == digest(formatted(design))
        and design["stage"] == side
        and design["electrically_eligible"] is True
        and test["gds"] == design["gds_sha256"]
        and test["spef"] == design["spef_sha256"]
        and test["sdc"] == design["sdc_sha256"],
        "different hardware inputs",
    )
    paths = test["paths"]
    require(
        paths["net"]
        == design["netlist"]
        == test["route"]["net"]
        == test["predicates"]["netlist"]
        and history.summary(paths) == test["coverage"]
        and test["map"]["source"] == design["rtl_sha256"]
        and test["exercise"]
        == {"inputs": 65536, "individual": 4, "guards": 37, "checks": 48 * 65540},
        "wrong netlist or missing coverage",
    )
    for entry in ("map", "route"):
        t = test[entry]
        require(
            t["physical"] is False
            and t["arbitrary_state_bits"] == 124
            and t["property"]
            == {
                **{f"check_{i}": "proved" for i in range(16)},
                "joint": "proved",
                **{"corrupt_" + k: "counterexample" for k in stage.maps.FAULTS},
            },
            "incomplete miter",
        )
    g = test["simulation"]
    require(
        test["predicates"]["proof"] == [testbench.HOLD, testbench.BREAK]
        and test["predicates"]["tested"] == len(paths["rows"]) == 288
        and g["directed_snapshots"] == 2 * paths["certified"]
        and g["device_tested"] is False
        and g["evidence"] == "functional_gate_simulation"
        and g["netlist"] == paths["net"]
        and set(g["mutations"]) == {"extra_pulse", "bad_data"}
        and g["words"] * 96 == g["trials"] * 48 == g["bus_reads"],
        "gate coverage",
    )
    registers = paths["registers"]
    require(
        {v["index"] for v in registers.values()} == set(range(124))
        and len(registers) == 124,
        "register placement coverage",
    )
    totals = {}
    for row in paths["rows"]:
        target = row["path"]
        key = (row["corner"], target["lane"], target["bit"])
        require(
            key not in totals
            and row["period_fs"] > 0
            and abs(sum(row["terms_fs"].values()) - row["period_fs"]) <= 5
            and row["terms_fs"]["uncertainty"] == 250000,
            "duplicated path or bad period",
        )
        start = registers[target["launch_q"][:-2]]["index"]
        stop = registers[target["capture_d"][:-2]]["index"]
        require(
            start == target["lane"] * 8 + target["launch"]
            and stop == target["lane"] * 8 + target["bit"],
            "lane geometry",
        )
        counts = [row[k]["count"] for k in history.FOUR]
        require(
            counts == sorted(counts, reverse=True)
            and 0 <= min(counts) <= max(counts) <= 65536
            and all(
                re.fullmatch("[0-9a-f]{64}", row[k]["sha256"]) for k in history.FOUR
            ),
            "path coverage sets",
        )
        totals[key] = row
    for c in witness.CORNERS:
        for i in p.LANES:
            records = [totals[c, i, k] for k in range(8)]
            peak = max(v["period_fs"] for v in records)
            require(
                peak == test["corners"][c]["bank_fs"][str(i)]
                and all(r["limiting"] == (r["period_fs"] == peak) for r in records),
                "wrong limiting period",
            )
            q = paths["limiting"][expected[str(i)]["arm"]][c]["lanes"][str(i)]
            select = [r for r in records if r["limiting"]]
            require(
                q["bits"] == [r["path"]["bit"] for r in select]
                and q["count"] <= min(r["stable_sides"]["count"] for r in select),
                "wrong limiting witnesses",
            )
    return test


def read(side, doc, programs, raw=False, fetch=False, admit=False):
    require(side in p.SIDES, "unknown side")
    label = "feedback-" + side
    root = p.RECORDS / side
    receipt = root / (label + ".json")
    key = digest(receipt.read_bytes())
    if side in PINS:
        require(key == PINS[side], "unbound integrated study")
    else:
        require(admit and raw, "unverified integrated record")
        print("ASSIGNMENT", side, key)
    records, proof = archives.read(label, ["study.json"], prefix=PREFIX, root=root)
    manifest = proof["manifest"]
    require(
        set(manifest["files"]) == {PREFIX + k for k in FILES},
        "incomplete study archive",
    )
    design = json.loads((delivery.ROOT / (side + "-report.json")).read_bytes())
    data = condition(side, doc, design, records["study.json"])
    table = history.products(data["paths"], p.assignments(doc["arms"], side))
    require(
        (root / "paths.csv").read_bytes() == table
        and digest(table) == manifest["files"][PREFIX + "paths.csv"],
        "path table drift",
    )
    if raw:
        verify(fetch)
        docs = archives.raw(proof, label, fetch)
        original = delivery.record(side, fetch)
        require(original[0] == design, "hardware archive disagreement")
        extra = delivery.inputs(side)[2][testbench.DEF]
        obj = unpack(json.loads(docs[PREFIX + "views.json"]))
        paths = testbench.recover(
            doc["arms"], side, original, {**obj, "def": extra, "programs": programs}
        )
        regenerated = testbench.reduced(doc["arms"], side, original, paths, obj)
        require(
            formatted(regenerated) == docs[PREFIX + "study.json"], "different raw study"
        )
    print(side, proof["pin"]["commit"], data["coverage"], flush=True)
    return data


def csv_summary(result):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "arm",
            "task",
            "first",
            "second",
            "assignment",
            "corner",
            "copy",
            "first_lane",
            "second_lane",
            "first_fs",
            "second_fs",
            "first_minus_second_fs",
            "control_ceiling_fs",
            "control_margin_fs",
            "order",
            "isolated",
            "transfer",
            "isolated_excess_fs",
        ]
    )
    for name, item in result["comparisons"].items():
        for side, signals in item["designs"].items():
            for c, v in signals.items():
                for pair in [*v["copies"], v]:
                    writer.writerow(
                        [
                            name,
                            item["task"],
                            *item["methods"],
                            side,
                            c,
                            pair.get("copy", "worst"),
                            *pair.get("lanes", ("", "")),
                            *pair["periods_fs"],
                            pair["delta_fs"],
                            pair["ceiling_fs"],
                            pair["control_margin_fs"],
                            pair["order"],
                            item["forecast"]["isolated"],
                            pair["agreement"]["isolated"],
                            pair["loss_fs"]["isolated"],
                        ]
                    )
    return buf.getvalue().encode()


def combined(doc, targets, inputs):
    result = contrast.evaluate(doc, targets, inputs)
    result.update(
        freeze=p.hashfile(forecast.FORECAST),
        studies={k: digest(formatted(v)) for k, v in inputs.items()},
    )
    table = csv_summary(result)
    require(len(table.splitlines()) == 55, "contrast dimensions")
    return {REGISTRY: formatted(result), DECISIONS: table}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--admit", action="store_true")
    cli.add_argument("--record", action="store_true")
    cli.add_argument("--side", choices=p.SIDES)
    cli.add_argument("--devices", action="store_true")
    args = cli.parse_args()
    doc, pool = p.check()
    frozen = forecast.check()
    group = (args.side,) if args.side else p.SIDES
    results = {
        k: read(k, doc, pool, args.raw or args.fetch, args.fetch, args.admit)
        for k in group
    }
    if args.devices:
        for k in group:
            devices.audit(k)
    if not args.side:
        blobs = combined(doc, frozen, results)
        if args.record:
            require(
                (args.raw or args.fetch)
                and not any(file.exists() for file in blobs)
                and not args.admit
                and set(PINS) == set(group),
                "verify both final stages first",
            )
            for file, blob in blobs.items():
                with file.open("xb") as out:
                    out.write(blob)
        for file, blob in blobs.items():
            require(file.read_bytes() == blob, "stale comparison")
            print(file.name, digest(blob))
        print(json.loads(blobs[REGISTRY])["primary_per_assignment"])
