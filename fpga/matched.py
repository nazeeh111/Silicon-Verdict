"""Reuse the qualified packet and bridge tests with each new arithmetic panel."""

import argparse
from contextlib import contextmanager
from pathlib import Path

import snapshot as board

from asic.deployment import stage
from firmware import matched
from manufacturing.records import digest, require

OUT = Path("build/fpga-matched")
SIDES = ("base", "exchange")
SELECTION = "02dd5123c4b6de81f251e6c8f580fe572c88fe8db23e448fa86bb81fdf2cd514"
DESIGNS = "ff9ae2a66e18af790f985c5a0da17cc56f68f5c181889c80b0fbb87e55f65eca"
INPUTS = (
    *board.INPUTS,
    "fpga/matched.py",
    "firmware/matched.py",
    "asic/deployment/stage.py",
    "asic/deployment/panel.py",
    "asic/deployment/records/panel.json",
    "asic/deployment/records/projects.json",
    "benchmark/unmapped/records/issued.json",
    "benchmark/unmapped/records/before-layout.json",
)


def corpus(side):
    require(side in SIDES, "board panel")
    words = [(0, 0), (255, 255), (205, 2), (37, 93), (53, 59), (39, 45), (129, 254)]
    requests = [(64 + i, [a, b, a, b]) for a, b in words for i in range(4)]
    requests.extend((80 + i, [197, 80, 197, (19 + 13 * i) % 256]) for i in range(15))
    return requests


def expected(side, mode, value):
    require(
        side in SIDES
        and type(mode) is int
        and mode in board.MODES
        and len(value) == 4
        and value[0] == value[2]
        and (mode >= 80 or value[1] == value[3]),
        "bad packet",
    )
    a, b, _, other = value
    return matched.expected(
        a, b, mode - 64 if mode < 80 else 2, (mode - 80, other) if mode >= 80 else None
    )


def image(side):
    return "silicon-verdict-matched-" + side + ".bin"


@contextmanager
def bound():
    # The archived SV5 workflow commits snapshot.py by hash. Bind just its
    # panel callbacks in a serial build. Restore every binding on errors.
    require(
        digest(stage.LOCK.read_bytes()) == DESIGNS
        and digest(stage.p.PANEL.read_bytes()) == SELECTION,
        "assignment drift",
    )
    doc, kits = stage.designs()
    require(
        tuple(tuple(doc["arms"][k]["coefficients"]) for k in stage.p.ARMS)
        == matched.COEFFICIENTS,
        "firmware targets",
    )
    bindings = {
        "OUT": OUT,
        "rtl": lambda side: kits[side]["src/project.v"],
        "paths": lambda side: (
            {k: digest(Path(k).read_bytes()) for k in INPUTS},
            doc["arms"],
        ),
        "corpus": corpus,
        "expected": expected,
        "image": image,
    }
    previous = {k: getattr(board, k) for k in bindings}
    original = board.flow.BUILD
    try:
        for key, value in bindings.items():
            setattr(board, key, value)
        yield doc, kits
    finally:
        for key, value in previous.items():
            setattr(board, key, value)
        board.flow.BUILD = original


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=(*SIDES, "all"))
    p.add_argument("--verify", type=Path)
    args = p.parse_args()
    with bound():
        for name in SIDES if args.panel == "all" else (args.panel,):
            if args.verify:
                board.verify(name, args.verify / name)
            else:
                board.build(name)
