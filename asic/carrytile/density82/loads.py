"""Evaluate the preselected 82% fill copies on all directed signal and tap paths."""

import argparse
import csv
import gzip
import io
import json
from collections import Counter
from fractions import Fraction

from asic.carryspan import timing
from asic.recurrence import archives
from characterization.library import verify
from manufacturing.comparison import CORNERS
from manufacturing.devices.sources import PNL
from manufacturing.loading import carry, collect, rational
from manufacturing.panels.tile_edge import transfer
from manufacturing.records import digest, formatted, require

from ..density78 import audit as prior
from ..density78 import carrier
from . import audit, delivery, process_check, stage

PLAN = "8b079535ec95162bdf43bc8600e395b990738a87465ca1bd6cee862642194a8d"
REGISTERED = "d5fb827e32644cf1dd76272a0a8c242cd785f699"
GATE = 10_000_000
GROUPS = ("data", "arithmetic", "bypass", "bit31", "taps", "clocks")
JOB = "process-placement-loads"


def protocol():
    require(
        digest((stage.HERE / "post-layout.md").read_bytes()) == PLAN,
        "changed per-wire protocol",
    )


def census(body):
    table = list(csv.DictReader(io.StringIO(body.decode())))
    require(
        len(table) == len({v["net"] for v in table}) > 0,
        "duplicate or empty signal list",
    )
    out = {}
    for k in GROUPS:
        observations = []
        for v in table:
            require(
                v[k] in {"0", "1"}
                and (v["data"] == "1") == ("1" in {v["arithmetic"], v["bypass"]}),
                "path flag",
            )
            if v[k] == "1":
                delta = Fraction(v["filler"]) - Fraction(v["bare"])
                require(
                    delta == Fraction(v["difference"])
                    and rational.sign(delta) == v["direction"],
                    "exact comparison",
                )
                observations.append(delta)
        require(observations, "empty population")
        out[k] = {
            "count": len(observations),
            "directions": dict(Counter(map(rational.sign, observations))),
            "at_least_0.01fF": dict(
                Counter(rational.sign(x) for x in observations if abs(x) >= GATE)
            ),
            "maximum": str(max(map(abs, observations))),
        }
    return out


def check(summary, body):
    require(
        summary["plan"] == PLAN
        and summary["physical"] is summary["approved"] is False
        and summary["units"] == "1e-24 F"
        and summary["paths"] == 960
        and len(summary["controls"]) == 3,
        "scope",
    )
    data = census(body)
    for k, row in data.items():
        block = summary["populations"][k]
        require(
            all(row[key] == block[key] for key in ("count", "directions", "maximum")),
            "changed summary",
        )
    require(
        summary["two_signs"]
        is ({"higher", "lower"} <= data["data"]["directions"].keys()),
        "sign claim",
    )
    return data


def frames(take, mode):
    return {f"{mode}-{c}.rpt": take(f"{mode}-{c}.rpt") for c in CORNERS}


def reconstruct(mode, take, reports, fetch):
    info = take(mode + "-delivery.json")
    table = frames(take, mode)
    for corner in CORNERS:
        stem = f"{mode}-{corner}"
        raw = json.loads(reports[prior.PREFIX + stem + ".json"])
        require(
            formatted(timing.decode(raw, mode, corner, info))
            == formatted(table[stem + ".rpt"]),
            "timing view",
        )
    paths = carry.read_paths(mode, "tile", info, table, reports)
    require(len(paths) == 960, "path census")
    receipt, doc, sel = process_check.read(mode)
    evidence = archives.raw(receipt, transfer.JOB, fetch)
    bundle, files = delivery.inspect(mode, fetch)
    require(
        formatted(bundle[0]) == formatted(info)
        and doc["netlists"][PNL] == digest(files[PNL]),
        "powered netlist",
    )
    carrier.restore(sel, files[carrier.GDS])
    antennas = doc["layouts"]["bare"]["inventory"]["devices_with_multiplicity"].get(
        "dantenna", 0
    )
    response = {"records": doc["networks"]}
    model = carry.prepare(
        mode,
        files[PNL],
        receipt,
        response,
        paths,
        evidence,
        transfer.PREFIX,
        PLAN,
        antenna_count=antennas,
    )
    archive = collect.packed(model)
    replay = json.loads(gzip.decompress(archive))
    outputs = carry.solve(
        mode,
        replay,
        files[PNL],
        response,
        receipt,
        frames=table,
        plan=PLAN,
        antenna_count=antennas,
    )
    data = check(json.loads(outputs["summary.json"]), outputs["exact.csv"])
    result = {
        "schema": "sv-active-loading-1",
        "plan": PLAN,
        "published": REGISTERED,
        "mode": mode,
        "timing": audit.PIN,
        "process": receipt["pin"],
        "geometry": doc["selection"],
        "data": data,
        "physical": False,
        "integrated": False,
        "approved": False,
        "decision": "HOLD",
        "model": digest(formatted(replay)),
    }
    return {
        **outputs,
        "graph.bin": archive,
        "study.json": formatted(result),
    }


def trial(mode, take, reports, fetch):
    results = reconstruct(mode, take, reports, fetch)
    data = json.loads(results["study.json"])["data"]
    out = timing.REPORTS / mode
    out.mkdir(exist_ok=False, parents=True)
    for k, body in results.items():
        with (out / k).open("xb") as f:
            f.write(body)
    print(
        "SIGNAL LOAD",
        mode,
        data["data"],
        {k: data[k]["directions"] for k in GROUPS},
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    fetch = cli.parse_args().fetch
    protocol()
    verify(fetch)
    take, records = prior.inputs(delivery, audit.PIN, audit.SOURCE, True, fetch)
    for mode in stage.MODES:
        trial(mode, take, records, fetch)
