"""Independent offline receipt checks, optionally including public implementation archives."""

import argparse
import json

from asic.accumulator import devices
from asic.recurrence import archives
from manufacturing.panels import diagnostic, extract

from . import delivery, design, local, recount, study, whole, windows
from .design import digest, formatted, require

RECEIPTS = {
    "mixed": "0b6e57b65a814bd733a1a539ce5b9b7e436016bb48bc9467c3608d8f3c4fecef",
    "swapped": "2eaca7556f28ee7ca58b485b078a9e25118cc1d46a5d273900900625035bd603",
}


def unrestricted(mode, raw=False, fetch=False):
    base = study.ROOT / "whole" / mode
    stage = "whole-" + mode
    folder = "audit/mixed/reports/"
    require(
        digest((base / (stage + ".json")).read_bytes()) == RECEIPTS[mode],
        "unknown unrestricted run",
    )
    docs, record = archives.read(stage, ["whole.json"], prefix=folder, root=base)
    require(
        set(record["manifest"]["files"]) == {folder + "whole.json"},
        "unregistered output",
    )
    if raw or fetch:
        archives.raw(record, stage, fetch)
    result = whole.verify(mode, docs["whole.json"])
    print(mode, "unrestricted", result)


def verify(raw=False, fetch=False):
    design.check()
    report, grid = recount.recount()
    require(
        formatted(report) == (study.ROOT / "replication.json").read_bytes()
        and grid == (study.ROOT / "contrasts.csv").read_bytes(),
        "recount differs",
    )
    require(
        formatted(windows.compute()) == (study.ROOT / "windows.json").read_bytes(),
        "sensitivity changed",
    )
    for mode in design.MODES:
        unrestricted(mode, raw, fetch)
        print(local.read(mode, recompute=raw or fetch))
        study.score(mode, raw, fetch)
        devices.audit(mode)
        if raw or fetch:
            diagnostic.verify(mode, fetch)
        extract.verify(mode, raw, fetch)
        if raw or fetch:
            again = delivery.compare_builds(fetch, mode)
            require(
                again
                == json.loads(
                    (delivery.PINS / (mode + "-comparison.json")).read_bytes()
                ),
                "comparison " + mode,
            )
    print("Two assignments, 120 comparisons. HOLD. No device evidence.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    verify(args.raw or args.fetch, args.fetch)
