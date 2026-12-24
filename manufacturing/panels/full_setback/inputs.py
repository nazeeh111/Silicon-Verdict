"""Reconstruct the 420 nm perimeter endpoint without flattening the routed GDS."""

import argparse
from pathlib import Path

from manufacturing.density import combine
from manufacturing.records import digest, formatted, require

from ..tile_edge import audit, geometry

HERE = Path(__file__).resolve().parent
PLAN = "3dec56d5566672c84a07e886c6593c0559a4df58a2f612f13c3093b664dcf512"
REV = "a6d8eff4d877c9a41d73bddba16611829ed7e17d"
WIDTH, HEIGHT = 202080, 154980
AREA = 5212009100
TARGET = 10961425440
BEFORE = 10928107575
PRIOR = "c547c9708dc6fa9611b9cb1be7ea260fc23ef442750a23ea6844c98d37f5dd64"


def recover(fetch=False):
    require(
        digest((HERE / "plan.md").read_bytes()) == PLAN
        and (WIDTH, HEIGHT) == (geometry.W, geometry.H)
        and TARGET * 100 == 35 * WIDTH * HEIGHT,
        "task changed",
    )
    base = geometry.original(geometry.SPECIAL, fetch)
    metal, _, drawn = geometry.seeds(base)
    sweep = audit.checked("sweeps.json", audit.SWEEPS)
    selected = audit.checked("selection.json", audit.SELECTION)
    (record,) = [t for t in selected["trials"] if t["edge_nm"] == 420]
    left = geometry.search.clip(sweep["210"]["rectangles"], 420)
    right = sorted(map(tuple, sweep["420"]["rectangles"]))
    boxes = combine.merge(left, right)
    combine.verify(boxes, metal, WIDTH, HEIGHT)
    require(
        record["combined_nm2"] == drawn + combine.measure(boxes) == BEFORE
        and record["set_sha256"] == digest(formatted(boxes)) == PRIOR
        and drawn == AREA
        and len(metal) == 21573
        and len(boxes) == 1124,
        "incorrect starting point",
    )
    return base, metal, boxes


def encode(metal, boxes):
    header = f"{WIDTH} {HEIGHT} {len(metal)} {len(boxes)}\n"
    return (
        header
        + "".join(
            " ".join(map(str, r)) + "\n" for dataset in (metal, boxes) for r in dataset
        )
    ).encode("ascii")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--write", type=Path)
    opt = cli.parse_args()
    _, wires, initial = recover(opt.fetch)
    buf = encode(wires, initial)
    print(
        "Original",
        len(wires),
        "Islands",
        len(initial),
        "Needed nm2",
        TARGET - BEFORE,
        digest(buf),
    )
    if opt.write:
        with opt.write.open("xb") as file:
            file.write(buf)
