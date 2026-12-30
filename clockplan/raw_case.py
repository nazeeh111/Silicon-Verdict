"""Bridge the setup planner to archived OpenSTA checks without a build tree."""

import argparse
import csv
import io
import json
import lzma
import zipfile
from pathlib import Path

from asic.carrytile.early import records as source

from . import examples, opensta, sheets
from .records import Grid, Protocol, parse, require

HERE = Path(__file__).resolve().parent
ORDER = (("carrytile-b108", "direct-first"), ("carryfliptile-b108", "neural-first"))
CASE = "c0-k05-q00000000"


def extract(z, mode, desired):
    path = "ui/direct-timing/" + mode + "-tt"
    metadata = json.loads(z.read(path + ".json"))
    require(
        metadata["mode"] == mode
        and metadata["corner"] == "tt"
        and metadata["physical"] is False,
        "mode",
    )
    stream = z.read(path + ".xz")
    require(opensta.sha(stream) == metadata["archive_sha256"], "unbound raw queries")
    matches = {
        metadata["reports"][view][name]: key for key, (view, name) in desired.items()
    }
    require(len(matches) == len(desired), "alias in query inventory")
    found = {}
    with lzma.LZMAFile(io.BytesIO(stream)) as f:
        while matches:
            prefix = f.read(4)
            require(len(prefix) == 4, "truncated group")
            length = int.from_bytes(prefix, "big")
            require(length <= opensta.LIMIT, "oversized check")
            data = f.read(length)
            require(len(data) == length, "truncated check")
            key = matches.pop(opensta.sha(data), None)
            if key is not None:
                found[key] = data
    return found


def manifest():
    blob = (source.HERE / source.RAW).read_bytes()
    source.validate_zip(blob)
    table = io.StringIO(newline="")
    writer = csv.DictWriter(table, fieldnames=opensta.HEADER, lineterminator="\n")
    writer.writeheader()
    files = {}
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        for k, (mode, run) in enumerate(ORDER):
            root = source.HERE.parent / "records" / mode
            doc = json.loads((root / "delivery.json").read_bytes())
            regs = doc["registers"]
            hold = mode + "-hold.json"
            names = {hold: ("base-0", "reg_min.json")}
            for lane, role, view, label, count, slot in [
                (
                    "sum0",
                    ("direct", "neural")[k],
                    "arithmetic-0",
                    "lane_0_rise_rise",
                    32,
                    5,
                ),
                (
                    "sum1",
                    ("neural", "direct")[k],
                    "arithmetic-0",
                    "lane_1_rise_rise",
                    32,
                    37,
                ),
                ("bypass0", "control", "bypass-0", "lane_0_rise", 32, None),
                ("bypass1", "control", "bypass-0", "lane_1_rise", 32, None),
                ("rest", "control", "base-0", "rest", 142, None),
                ("echo", "control", "base-0", "echo", 2, None),
            ]:
                file = mode + "-" + label + ".json"
                names[file] = (view, label + ".json")
                row = {
                    "case": CASE,
                    "stimulus": "a0000001f-q00000000-c0",
                    "weight": 1 << 57,
                    "run": run,
                    "clock": run,
                    "method": role,
                    "lane": lane,
                    "setup_file": file,
                    "hold_file": hold,
                    "hold_count": 142,
                    "setup_count": count,
                    "timing_clock": "clk",
                    "period_ps": 125000,
                    "uncertainty_ps": 250,
                }
                if slot is not None:
                    row.update(
                        bit=5,
                        held=0,
                        before=31,
                        after=32,
                        startpoint=regs["source"] + "/Q",
                        endpoint=regs["state"][slot] + "/D",
                        launch="rise",
                    )
                writer.writerow(row)
            files.update(extract(archive, mode, names))
    return table.getvalue().encode(), files


def rebuild():
    table, files = manifest()
    result, receipt = opensta.convert(table, files.__getitem__)
    require(
        len(files) == 14 and receipt["rows"] == 12 and receipt["cases"] == 1,
        "bridge size",
    )
    del files
    (case,) = parse(result)
    (reference,) = [t for t in parse(examples.encode(examples.adder())) if t.id == CASE]
    require(
        (case.id, case.weight, case.stimulus)
        == (reference.id, reference.weight, reference.stimulus),
        "case identity",
    )
    for a, b in zip(case.runs, reference.runs, strict=True):
        require(a.label == b.label and a.clock == b.clock, "assignments")
        direct = {k.lane: k for k in a.lanes}
        for c in b.lanes:
            if c.lane == "background":
                require(
                    max(direct[x].setup for x in ("echo", "rest")) == c.setup,
                    "background",
                )
            else:
                require(
                    c.setup == direct[c.lane].setup
                    and c.method == direct[c.lane].method,
                    "endpoint",
                )
            # Conservative floor on the imported minimum slack.
            require(all(0 <= c.hold - x.hold <= 1 for x in a.lanes), "hold")
    two = sheets.generate(result, Protocol(Grid(), reversal=True), 2)[0]
    one = sheets.generate(result, Protocol(Grid(), reversal=True), 1)[0]
    require(
        two["covered_cases"] == 1
        and one["covered_cases"] == 0
        and two["unknown_hold_rows"] == 0,
        "missing raw setup decision",
    )
    return {
        "schema": "silicon-verdict-raw-case-1",
        "evidence": "conditional_setup_model",
        "decision": "HOLD",
        "approved": False,
        "physical": False,
        "measurements": 0,
        "source_zip": source.ZIP,
        "receipt": receipt,
        "case": case.id,
        "minimum": len(two["full_cover_lower_bound"]),
        "settings_fs": two["requests_fs"],
        "error_limit_fs": two["last_delivery_fs"],
        "one_setting": one["covered_cases"],
        "windows": two["full_cover_lower_bound"],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    a = cli.parse_args()
    summary = rebuild()
    content = sheets.packed(summary)
    dest = HERE / "raw-case.json"
    if a.record:
        with dest.open("xb") as f:
            f.write(content)
    require(dest.read_bytes() == content, "different raw case")
    print(
        "Verified",
        summary["case"],
        "from 14 raw reports, settings fs",
        summary["settings_fs"],
        "limit fs",
        summary["error_limit_fs"],
    )


if __name__ == "__main__":
    main()
