"""Reconcile the carrier comparison with all original review streams and SPICE bytes."""

import argparse
import json

from asic.recurrence import archives
from manufacturing import dsp_pex
from manufacturing.devices import schematic
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import process, technology

HERE = technology.HERE / "records"
PREFIX = "audit/carrier27/process/reports/"
FILES = {
    "comparison.json",
    "bare-checks.json",
    "filler-checks.json",
    "bare.json",
    "filler.json",
    "drawing.json",
}
SOURCE = "e3c028e8bdabd4799bfa1de3c00322f462bfca5c"
PIN = "81a4be84a302ecc1686f43234dd29df85e558f13e3dd9d29924930bcc3b84273"


def compare(mode, report, previous, header):
    require(
        set(report)
        == set(header) | {"networks", "layouts", "numeric", "spelling", "comparison"}
        and formatted({k: report[k] for k in header}) == formatted(header),
        "wrong carrier run",
    )
    require(
        mode == report["design"]
        and report["decision"] == "HOLD"
        and report["physical"] is report["integrated"] is report["approved"] is False,
        "scope",
    )
    comparison = process.analyze(report, previous)
    require(formatted(comparison) == formatted(report["comparison"]), "edited finding")
    for row in report["networks"].values():
        require(
            sum(row["signs"].values()) == row["capacitors"], "wrong capacitor signs"
        )
    return comparison


def one(mode, raw=False, fetch=False):
    folder = HERE / mode
    payload, receipt = archives.read(
        process.STAGE, ["comparison.json"], root=folder, prefix=PREFIX
    )
    report = payload["comparison.json"]
    meta = receipt["manifest"]
    require(
        meta["head_sha"] == SOURCE
        and set(meta["files"]) == {PREFIX + k for k in FILES},
        "run binding",
    )
    header, _, _, previous = process.inputs(mode)
    comparison = compare(mode, report, previous, header)
    for k in process.KINDS:
        require(
            digest(formatted(report["layouts"][k]))
            == meta["files"][PREFIX + k + "-checks.json"],
            "per-layout report mismatch",
        )
    if raw or fetch:
        files = archives.raw(receipt, process.STAGE, fetch)
        counts = {
            name: extract.read_text(files[PREFIX + name + ".json"], row)
            for name, row in report["networks"].items()
        }
        require(
            dsp_pex.scores(counts) == report["spelling"]
            and extract.quantify(counts) == report["numeric"],
            "SPICE network mismatch",
        )
        # Independently decode the upstream evidence too. This compares the
        # full multiset, not just counts, sums, diagnostic hashes or filenames.
        alternative = "edge-four" if mode == "four" else "fine-exchange4"
        _, original, _ = extract.stage(alternative)
        before = json.loads((original / (extract.STAGE + ".json")).read_bytes())
        require(
            digest(formatted(before)) == extract.PINS[alternative], "upstream receipt"
        )
        previous_raw = archives.raw(before, extract.STAGE, fetch)
        require(
            previous_raw[extract.PREFIX + "response.json"]
            == (original / "response.json").read_bytes(),
            "different upstream report",
        )
        for name, (terms, values) in counts.items():
            earlier = extract.read_text(
                previous_raw[extract.PREFIX + name + ".json"], previous["pex"][name]
            )
            contrast = comparison["network"][name]
            require(
                (terms == earlier[0])
                == ("spice_cap_sha256" not in contrast["different_fields"])
                and (values == earlier[1])
                == ("values_sha256" not in contrast["different_fields"]),
                "cross-revision capacitor mismatch",
            )
    return {
        "receipt": digest((folder / (process.STAGE + ".json")).read_bytes()),
        "run": receipt["pin"]["run"],
        "archive": receipt["pin"]["commit"],
        "design": mode,
        "streams": header["streams"],
        "instances": previous["inventory"]["instances"],
        "mos": sum(previous["inventory"]["devices_with_multiplicity"].values()),
        **comparison,
    }


def summary(rows):
    require(
        list(rows) == list(process.LAYOUTS)
        and len({r["run"] for r in rows.values()}) == 2
        and len({gds for r in rows.values() for gds in r["streams"].values()}) == 6,
        "missing or duplicated stream",
    )
    layouts = [l for r in rows.values() for l in r["layout"].values()]
    nets = [n for r in rows.values() for n in r["network"].values()]
    return {
        "schema": "sv-carrier27-contrast-1",
        "source": SOURCE,
        "technology": technology.PIN,
        "layouts": rows,
        "lvs_controls_correct": sum(
            x["matches"][f] is (f == "reference")
            for x in layouts
            for f in schematic.FAULTS
        ),
        "device_reports_unchanged": sum(x["devices_unchanged"] for x in layouts),
        "block_reports_unchanged": sum(x["drc_unchanged"] for x in layouts),
        "capacitors": sum(x["capacitors"] for x in nets),
        "identical_text": sum(x["identical_spice_text"] for x in nets),
        "identical_capacitors": sum(
            "spice_cap_sha256" not in x["different_fields"] for x in nets
        ),
        "physical": False,
        "approved": False,
        "integrated": False,
        "decision": "HOLD",
    }


def audit(raw=False, fetch=False, record=False):
    rows = {k: one(k, raw, fetch) for k in process.LAYOUTS}
    result = summary(rows)
    path = HERE / "process.json"
    if record:
        require(PIN is None and (raw or fetch), "first record requires complete replay")
        with path.open("xb") as out:
            out.write(formatted(result))
    else:
        require(digest(path.read_bytes()) == PIN, "untrusted comparison")
    require(path.read_bytes() == formatted(result), "comparison differs")
    print(
        digest(formatted(result)),
        {
            k: v
            for k, v in result.items()
            if k not in ("layouts", "source", "technology")
        },
    )
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("record", "fetch", "raw"):
        cli.add_argument("--" + name, action="store_true")
    args = cli.parse_args()
    audit(args.raw, args.fetch, args.record)
