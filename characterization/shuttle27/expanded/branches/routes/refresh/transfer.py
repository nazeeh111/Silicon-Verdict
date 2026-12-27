"""Check all admissible reflected footprints before reusing any policy bound."""

import csv
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from ... import place, verify
from .. import independent, policies, prepare

ROOT = Path(__file__).resolve().parent
SNAPSHOT = "368d3cfa63f88d4a0b85b5899a02b435ad979cf657b69656713cfa1193e82c76"
CSV = "48b22a29f292c36efaffb3154e69a3e5c0b388a1cf0ab4a69a037ce89a2e6833"


def inputs():
    text = (ROOT / "snapshot.json").read_bytes()
    raw = (ROOT / "free.csv").read_bytes()
    require(
        digest(text) == SNAPSHOT and digest(raw) == CSV, "changed December 27 drawing"
    )
    info = json.loads(text)
    require(
        info["free_sha256"] == CSV
        and info["previous_free_sha256"] == independent.CSV
        and info["decision"] == "HOLD"
        and all(
            info[x] is False
            for x in ("submitted", "assigned", "physical", "approved", "quotation")
        ),
        "scope",
    )
    header, *rows = csv.reader(raw.decode("ascii").splitlines())
    require(
        header == ["x_nm", "y_nm", "width_nm", "height_nm"]
        and len(rows) == info["tiles"]["available"] == 170,
        "address file",
    )
    board = set()
    for line in rows:
        x, y, w, h = map(int, line)
        p = place.grid.X.index(x), 27 - place.grid.Y.index(y)
        require((w, h) == (202080, 154980) and p not in board, "tile shape")
        board.add(p)
    before = place.free_grid()
    require(
        board < before
        and sorted(map(place.grid.address, before - board)) == info["removed"],
        "different withdrawals",
    )
    compare(before, board)
    return info, board


def compare(before, after):
    for shape in ("1x1", "2x2"):
        require(
            place.opportunities(before, shape) == place.opportunities(after, shape),
            "a usable reflected option changed",
        )


def physical():
    # Decode the old coordinates to selector IDs from their selector IDs.
    # Compare the raw rows before translating the unchanged controls.
    old = verify.decode("free.csv", independent.CSV)
    raw = (ROOT / "free.csv").read_bytes()
    require(digest(raw) == CSV, "new coordinates")
    keep = {
        tuple(map(int, r))
        for r in list(csv.reader(raw.decode("ascii").splitlines()))[1:]
    }
    points = {}
    for (i, j), code in old.items():
        x = 490080 + i * 217440 + 86400 * int(i >= 10)
        y = 451140 + (27 - j) // 2 * 396900 + 238140 * ((27 - j) % 2)
        if (x, y, 202080, 154980) in keep:
            points[i, j] = code
    require(len(keep) == len(points) == 170, "not a free subset")
    for size in (1, 2):
        require(
            verify.fits(old, size, size)[1] == verify.fits(points, size, size)[1],
            "paired positions differ",
        )
    return points


def audit():
    info, board = inputs()
    points = physical()
    require({p: place.grid.address(p) for p in board} == points, "decoder disagreement")
    raw = policies.OUTPUT.read_bytes()
    require(digest(raw) == prepare.CERT, "policy proof")
    doc = json.loads(raw)
    independent.audit(doc)
    routes = tuple(map(tuple, doc["optimum"]["routes"]))
    require(
        doc["optimum"]["guarantee"] == 14 and len(routes) == 3, "original guarantee"
    )
    after = set(points.values())
    touched = set()
    count = {}
    for shape in place.grid.TYPES:
        w, h = map(int, shape.split("x"))
        old = place.grid.fits(place.free_grid(), shape)
        new = place.grid.fits(board, shape)
        footprints, paired = verify.fits(points, w, h)
        stats = place.grid.count(new)
        require(
            len(paired) == stats["mirrored_anchors"]
            and len(set(paired.values())) == stats["mirrored_pairs"]
            and footprints == stats["footprints"],
            "different footprint counts",
        )
        count[shape] = {
            "old": len(set(old.values())),
            "now": footprints,
            "pairs": len(set(paired.values())),
            "anchors": len(paired),
        }
        if w == h:
            touched.update(s for pair in paired.values() for s in pair)
    require(
        not touched.intersection(info["removed"]), "withdrawn inside required footprint"
    )
    # All losses in the original certificate and every saved trial transfer.
    for record in doc["examples"].values():
        require(
            set(record["lost"]) <= after
            and policies.evaluate(board, routes, record["lost"]) == record,
            "changed backup",
        )
    block = doc["examples"]["all_blocked"]
    require(
        len(block["lost"]) == 15 and block["unrestricted"]["panels"] == 0,
        "lost upper bound",
    )
    before = doc["examples"]["no_loss"]
    return {
        **place.HOLD,
        "coordinates": CSV,
        "proof": prepare.CERT,
        "lost": info["removed"],
        "free": len(board),
        "used_in_some_reflected_pair": len(touched),
        "footprints": count,
        "surviving_examples": len(doc["examples"]),
        "three": before["three_routes"],
        "any": before["unrestricted"],
        "arbitrary_new_losses": 14,
        "blocking_set": block["lost"],
    }


if __name__ == "__main__":
    report = audit()
    require(
        (ROOT / "result.json").read_bytes() == formatted(report), "changed map report"
    )
    print(report["footprints"], "guarantee", report["arbitrary_new_losses"], "HOLD")
