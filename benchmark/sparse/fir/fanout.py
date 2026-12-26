"""Trace all ideal-wire warnings to their original OpenSTA fanout reports."""

import argparse
import json
import re
from collections import Counter

from asic.recurrence import archives
from benchmark.product import io

from . import audit, rig
from .certificate import check

PATH = audit.HERE / "records" / "limits.json"
PATTERN = re.compile(r"(bankX\d+/Q)\s+(\d+)\s+(\d+)(?:\s+(-\d+))?\s+\(VIOLATED\)")


def fanout(text):
    heading = [
        line.split()
        for line in text.splitlines()
        if line and not line.startswith("-") and "VIOLATED" not in line
    ]
    check(
        heading == [["max", "fanout"], ["Pin", "Limit", "Fanout", "Slack"]],
        "unrecognized report",
    )
    hits = {}
    for line in text.splitlines():
        if "VIOLATED" not in line:
            continue
        match = PATTERN.fullmatch(line)
        check(match is not None, "unexpected limit line")
        name, maximum, count, slack = match.groups()
        excess = int(count) - int(maximum)
        # Preserve the missing slack column for fanout nine. The two
        # reported counts suffice to calculate the size of that excess.
        check(
            int(maximum) == 8
            and excess > 0
            and name not in hits
            and (
                (slack is None and excess == 1)
                or (slack is not None and -int(slack) == excess)
            ),
            "fanout arithmetic",
        )
        hits[name] = int(count)
    check(hits and text.count("VIOLATED") == len(hits), "missing fanout violation")
    return hits


def verify(fetch=False, raw=False):
    maps = audit.reports(PATH.parent, ["map-" + k for k in "abcd"])
    affected = {
        j: v["ideal"]["limit_violations"]
        for j, v in maps.items()
        if v["ideal"]["limit_violations"]
    }
    data = json.loads(PATH.read_bytes())
    parsed = {j: fanout(v) for j, v in data.items()}
    check(
        {k: len(d) for k, d in parsed.items()} == affected, "incomplete warning census"
    )
    counts = Counter(y for hit in parsed.values() for y in hit.values())
    check(counts == {9: 3, 10: 52, 11: 6}, "unexpected fanout distribution")
    if raw or fetch:
        d = json.loads(audit.read(PATH.parent / "map-d.json.z"))
        receipt = d["receipt"]
        check(
            receipt["pin"]
            == json.loads((audit.HERE / "maps.json").read_bytes())["batches"]["map-d"][
                "pin"
            ],
            "wrong job",
        )
        raw_files = archives.raw(receipt, rig.stage("map-d"), fetch)
        check(data.keys() <= d["results"].keys(), "another batch has warnings")
        for j, expected in data.items():
            stamp, files = io.decode("map-d", j, raw_files[rig.PREFIX + j + ".json"])
            check(
                stamp["input"] == maps[j]["source"]
                and files["tt-limits.rpt"] == expected,
                "changed report",
            )
    print(
        len(data), "ideal maps", sum(counts.values()), "fanout warnings", dict(counts)
    )
    return parsed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--raw", action="store_true")
    opts = parser.parse_args()
    verify(opts.fetch, opts.raw)
