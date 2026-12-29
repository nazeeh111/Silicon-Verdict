"""Reconstruct the F-series reference paths from the archived OpenSTA replies.

The fast replay reads the small table. --raw reopens every signed bypass report
as well as the unrestricted setup, hold, control and annotation records.
"""

import argparse
import json
import zlib
from itertools import pairwise
from pathlib import Path

from asic.carryspan import timing
from asic.carrytile.bypass.design import write
from asic.carrytile.encoded.layout import analyze, capture, delivery, stage
from manufacturing.records import digest, formatted, require

from . import schedule as s

PLAN = "9eb57e16a037c83571a64d0da5e5b31cb4e15e07fb892f63f4b1ba07b6807258"
FILES = {
    analyze.HERE
    / "views.json": "6312f8f7be9be602d0f57a1b76771c3ccefb7913f987fa5575523537b17322a0",
    analyze.INPUTS: "70d09901c9941540918e6563f9d450ce3c71d87dfa1cffe7f687cab3535342d3",
    s.ROOT
    / "results.json": "75758a16194588aba19196de3f92cc081cbce8c187d609f43ef9aa3c0cca2525",
    s.ROOT
    / "ties.json": "17b96d9731c79f657410295fcefcc277763f8e4cb2194f2af07fcb04da84812e",
}
NAME = "reference.json.z"
TABLE = "b6f727f35d7948c5607669b9b4399312778a4b0d070baec03922782c76de3c9c"


def sources():
    plan = (s.ROOT / "control-plan.md").read_bytes()
    require(digest(plan) == PLAN, "control protocol")
    for path, h in FILES.items():
        require(h.encode() in plan and digest(path.read_bytes()) == h, "study inputs")
    base = json.loads((analyze.HERE / "views.json").read_bytes())
    require(
        base["physical"] is base["approved"] is False and base["decision"] == "HOLD",
        "scope",
    )
    return base["views"]


def reconstruct():
    """Audit each raw direction, stage order and pin identity before projecting."""
    known = sources()
    result = {}
    with analyze.restore() as folder:
        for mode in stage.MODES:
            doc = delivery.package(mode)[0]
            regs = doc["registers"]
            for corner in s.CORNERS:
                key = mode + "-" + corner
                reports = capture.read(mode, corner, doc, folder)
                other = timing.check_base(reports["base", 0], regs, 0, width=64)
                require(other == known[key]["unrestricted"], "unrestricted report")
                entries = []
                for mask in range(4):
                    streams = timing.directed(reports["bypass", mask], regs, "bypass")
                    for c, sign in enumerate(("rise", "fall")):
                        rows = streams[sign]
                        require(
                            [p["end"] for p in rows] == [*range(64), *range(106, 122)]
                            and all(
                                int(r["end_direction"])
                                == (c ^ ((mask >> (j // 32)) & 1) if j < 64 else c)
                                for j, r in enumerate(rows)
                            ),
                            "bypass or tap direction",
                        )
                        times = [r["period_fs"] for r in rows]
                        require(
                            times[64:] == known[key]["taps_fs"][sign], "tap identity"
                        )
                        entries.append(times[:64])
                result[key] = entries
                print(key, "checked", len(entries) * 80, "paths", flush=True)
                del reports
    validate(result, known)
    return formatted(result)


def validate(result, known):
    keys = {k + "-" + t for k in stage.MODES for t in s.CORNERS}
    require(set(result) == set(known) == keys, "incomplete layout coverage")
    for key, panel in result.items():
        view = known[key]
        other = view["unrestricted"]
        require(
            other["control_fs"] > 0
            and other["rest"] == 142
            and other["echo"] == 2
            and min(other["setup_slack_fs"], other["hold_slack_fs"]) > 0
            and len(panel) == 8,
            "base paths",
        )
        for n, row in enumerate(panel):
            sign = ("rise", "fall")[n % 2]
            peak = view["bypass"][n // 2][sign]
            taps = view["taps_fs"][sign]
            require(
                len(row) == 64
                and len(taps) == 16
                and all(type(p) is int and 0 < p < timing.PERIOD for p in row + taps)
                and all(x < y for x, y in pairwise(taps))
                and peak == {"contrary": [], "peak_fs": [max(row[:32]), max(row[32:])]},
                "peak, order or units",
            )


def read(path=s.ROOT):
    known = sources()
    d = zlib.decompressobj()
    raw = d.decompress((path / NAME).read_bytes(), 300_000)
    require(d.eof and not d.unused_data and digest(raw) == TABLE, "bypass path table")
    data = json.loads(raw)
    validate(data, known)
    return data, known


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--raw", action="store_true")
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    if args.out or args.raw:
        body = reconstruct()
        print(len(body), "table bytes", digest(body))
        require(TABLE == digest(body), "regenerated table identity")
        if args.out:
            write(args.out, {NAME: zlib.compress(body, 9)})
    data, _ = read(args.out or s.ROOT)
    if args.raw or args.out:
        require(formatted(data) == body, "reconstruction")
    print(64 * 8 * len(data), "bypass endpoint periods. Extracted models only.")
