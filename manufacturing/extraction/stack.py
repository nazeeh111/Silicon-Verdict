"""Minimal middle-layer fill experiments with named overlapping electrodes."""

import argparse
import json
from pathlib import Path
from struct import pack

from manufacturing.records import REV, digest, formatted, require

from .probe import BUILD, HERE, MAGIC, PINS, box, h, label, name, probe, setup, word

STACKS = {10: (8, 30), 30: (10, 50), 50: (30, 126)}
CASES = {"bare": 0, "one": 1, "filler": 16, "offset": 16, "drawing": 16}


def fixture(mid, kind):
    require(mid in STACKS and kind in CASES, "wrong geometry")
    lo, hi = STACKS[mid]
    dates = pack(">12h", *([2026, 12, 14, 0, 0, 0] * 2))
    records = [
        h(0x0002, 600),
        word(0x0102, dates),
        name(0x0206, "SV"),
        word(0x0305, bytes.fromhex("3e4189374bc6a7f03944b82fa09b5a54")),
        word(0x0502, dates),
        name(0x0606, "fixture"),
    ]
    for layer, text in ((lo, "LOW"), (hi, "HIGH")):
        records.extend(
            [box(layer, 0, 0, 0, 100000, 4000), label(layer, text, 1000, 2000)]
        )
    for i in range(CASES[kind]):
        x = 3000 + 6000 * i
        y = 100000 if kind == "offset" else 0
        records.append(
            box(mid, 0 if kind == "drawing" else 22, x, y, x + 4000, y + 4000)
        )
    return b"".join([*records, word(0x0700), word(0x0400)])


def record(rows):
    return {
        "mode": "middle_metal",
        "tool": MAGIC,
        "technology": PINS,
        "revision": REV,
        "physical": False,
        "authorization": False,
        "plan": digest((HERE / "stack.md").read_bytes()),
        "result": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdk", type=Path, default=Path("build/ihp"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rc = setup(args.pdk)
    rows = {}
    for layer in STACKS:
        for kind in CASES:
            key = f"{layer}-{kind}"
            r = probe(rc, fixture(layer, kind), BUILD / "middle" / key, "fixture")
            rows[key] = r
            print(
                "STACK",
                key,
                json.dumps(r, sort_keys=True, separators=(",", ":")),
                flush=True,
            )
    doc = formatted(record(rows))
    (BUILD / "stack.json").write_bytes(doc)
    print("STACK-DIGEST", digest(doc), flush=True)
    if args.check:
        require(
            doc == (HERE / "stack.json").read_bytes(), "different middle-layer response"
        )


if __name__ == "__main__":
    main()
