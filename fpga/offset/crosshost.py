"""Publish only relative Yosys source annotations in the local routing reports."""

import argparse
import json
import re
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import build, check

MAC = {
    "offsetwide": "e2c59932d2ddca90ac3bd650e4e723b5da249756f3e5f3bd5d36c7a5c874dfd4",
    "offsetswapwide": "bcfdcd342b236b1802ad583d9cc68230b15eaae0d4e9e22129615cedd969995c",
}
ROOT = build.HERE / "mac"


def normalize(key, local):
    data = {f: (local / key / f).read_bytes() for f in build.ARTIFACTS}
    before = check.audit(key, data, False)
    route = data["route.json"]
    cleaned, total = re.subn(
        rb'/Users/[^/"\s]+/[^" \n]+?/share/yosys/', b"share/yosys/", route
    )
    require(total == 13 and b"/Users/" not in cleaned, "tool annotation")
    require(build.timing(json.loads(cleaned)) == before["route"], "route change")
    result = {**data, "route.json": cleaned}
    before["annotation"] = {
        "original_report": digest(route),
        "original_summary": digest(data["summary.json"]),
        "relative_prefixes": total,
    }
    before["files"]["route.json"] = digest(cleaned)
    result["summary.json"] = formatted(before)
    require(
        all(b"/Users/" not in b and b"/home/" not in b for b in result.values()),
        "local path",
    )
    check.audit(key, result, False)
    return result


def main(local=None):
    check.check(local=ROOT)
    for key, pin in MAC.items():
        data = {f: (ROOT / key / f).read_bytes() for f in build.ARTIFACTS}
        standard = {f: (check.ROOT / key / f).read_bytes() for f in build.ARTIFACTS}
        require(digest(data["controller.bin"]) == pin != check.PINS[key], "local image")
        if local is not None:
            require(normalize(key, local) == data, "local tool reports changed")
        a = check.audit(key, standard)
        b = check.audit(key, data, False)
        for field in (
            "top",
            "sources",
            "seed",
            "session_controls",
            "pin_controls_each",
        ):
            require(a[field] == b[field], "changed contract " + field)
        x, y = a["route"], b["route"]
        require(
            x["clock_mhz"] == y["clock_mhz"] == 12 and x["cells"] == y["cells"],
            "resource comparison",
        )
        print(
            key,
            x["cells"],
            "cells. Mac minus Linux in MHz",
            round(y["clock_estimate_mhz"] - x["clock_estimate_mhz"], 6),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--original", type=Path, help="compare original local routing logs"
    )
    main(parser.parse_args().original)
