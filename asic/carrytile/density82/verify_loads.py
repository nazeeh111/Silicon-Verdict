"""Verify the complete passive loading study and its independently bounded values."""

import argparse
import csv
import gzip
import io
import json
import zlib
from collections import Counter
from fractions import Fraction

from asic.recurrence import archives
from characterization.library import verify
from manufacturing.loading import rational
from manufacturing.records import digest, formatted, require

from ..density78 import audit as prior
from . import audit, delivery, loads, process_check, stage

DEST = stage.HERE / "records/loads"
REVISION = "5ab529e191f83c01066d758ccd11e4db590c5f2f"
PIN = {
    "run": "51952482392",
    "commit": "060cb7205a175d29a9d9e6d9dc1b5cc8ace54a6b",
    "manifest_sha256": "b119a604f27ab3891362aa0bb3c16a995af62f3656aa8db4bc8bf6b73838e069",
}
NAMES = ("summary.json", "study.json", "exact.csv", "signals.csv")
FF = 10**9


def receipt():
    rec = json.loads((DEST / "receipt.json").read_bytes())
    header = archives.check(rec, loads.JOB)
    require(
        rec["pin"] == PIN
        and header["head_sha"] == REVISION
        and digest(formatted(header)) == PIN["manifest_sha256"]
        and set(header["files"])
        == {
            prior.PREFIX + m + "/" + k
            for m in stage.MODES
            for k in (*NAMES, "graph.bin")
        },
        "wrong load archive",
    )
    return rec


def files(rec, mode):
    out = {}
    for name in NAMES:
        body = zlib.decompress((DEST / (mode + "-" + name + ".z")).read_bytes())
        require(
            digest(body) == rec["manifest"]["files"][prior.PREFIX + mode + "/" + name],
            "different " + name,
        )
        out[name] = body
    return out


def table(body):
    return list(csv.DictReader(io.StringIO(body.decode("ascii"))))


def enclosures(exact, bounds):
    require(
        len(exact)
        == len(bounds)
        == len({r["net"] for r in exact})
        == len({r["spice_node"] for r in bounds})
        > 0,
        "different node populations",
    )
    data = {}
    for point, row in zip(exact, bounds, strict=True):
        name = point["net"]
        require(
            name == row["signal"] and all(row[k] == point[k] for k in loads.GROUPS),
            "crossed or reclassified terminals",
        )
        for kind in ("bare", "filler"):
            rational.check(row, kind, Fraction(point[kind]))
        delta = Fraction(point["filler"]) - Fraction(point["bare"])
        require(
            int(row["filler_change_lo"]) <= delta <= int(row["filler_change_hi"])
            and delta == Fraction(point["difference"])
            and point["direction"] == rational.sign(delta),
            "outside difference interval",
        )
        flags = {k for k in loads.GROUPS if row[k] == "1"}
        require(
            flags and ("bit31" not in flags or "data" in flags), "malformed membership"
        )
        if "data" in flags:
            data[name] = delta
    return data


def result(mode, output):
    loads.protocol()
    study, summary = [json.loads(output[k + ".json"]) for k in ("study", "summary")]
    rec, base, _ = process_check.read(mode)
    require(
        study["schema"] == "sv-active-loading-1"
        and study["mode"] == summary["mode"] == mode
        and study["plan"] == loads.PLAN
        and study["published"] == loads.REGISTERED
        and study["timing"] == audit.PIN
        and study["process"] == rec["pin"]
        and study["geometry"] == base["selection"]
        and summary["source"] == rec["pin"]["commit"]
        and study["integrated"] is study["physical"] is study["approved"] is False
        and study["decision"] == "HOLD"
        and set(summary["controls"]) == {"gate", "width", "swap"},
        "unbound model",
    )
    totals = loads.check(summary, output["exact.csv"])
    exact = table(output["exact.csv"])
    data = enclosures(exact, table(output["signals.csv"]))
    require(
        summary["nets"] == len(exact)
        and totals == study["data"]
        and len(data) == totals["data"]["count"],
        "census mismatch",
    )
    stats = totals["data"]
    require(
        stats["directions"] == dict(Counter(map(rational.sign, data.values())))
        and stats["at_least_0.01fF"]
        == dict(Counter(rational.sign(v) for v in data.values() if 100 * abs(v) >= FF))
        and max(map(abs, data.values())) == Fraction(stats["maximum"]),
        "inconsistent signs or threshold",
    )
    return data, summary


def compare(mode, output, raw, take, reports, fetch):
    results = loads.reconstruct(mode, take, reports, fetch)
    for name in NAMES:
        require(
            output[name] == results[name] == raw[prior.PREFIX + mode + "/" + name],
            "reconstruction " + name,
        )
    graphs = [
        gzip.decompress(blob)
        for blob in (results["graph.bin"], raw[prior.PREFIX + mode + "/graph.bin"])
    ]
    require(
        graphs[0] == graphs[1]
        and digest(formatted(json.loads(graphs[0])))
        == json.loads(output["study.json"])["model"],
        "different transistor or capacitor graph",
    )


def run(raw=False, fetch=False):
    require(not fetch or raw, "use --raw with --fetch")
    rec = receipt()
    if raw:
        verify(fetch)
        archived = archives.raw(rec, loads.JOB, fetch)
        take, reports = prior.inputs(delivery, audit.PIN, audit.SOURCE, True, fetch)
    for mode in stage.MODES:
        material = files(rec, mode)
        data, summary = result(mode, material)
        if raw:
            compare(mode, material, archived, take, reports, fetch)
        for fn in (min, max):
            name = fn(data, key=data.get)
            print(mode, name, f"{float(data[name] / FF):+.9f} fF")
        print(
            mode,
            summary["paths"],
            "paths",
            summary["nets"],
            "nets",
            len(data),
            "distinct data nets",
            summary["populations"]["data"]["directions"],
            "HOLD",
            flush=True,
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--fetch", action="store_true")
    run(**vars(cli.parse_args()))
