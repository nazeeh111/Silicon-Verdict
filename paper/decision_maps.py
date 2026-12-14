"""Plot actual DEF cell footprints on both sides of the one-tile reversal."""

import argparse
import json
import struct
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from figures import chunk

BASE = Path(__file__).resolve().parent
DATA = BASE.parent / "asic/accumulator"
COLORS = {0: (205, 213, 222), 1: (15, 76, 160), 2: (174, 72, 9), 3: (40, 40, 54)}


def plot(key):
    site = json.loads((DATA / "placement" / (key + ".json")).read_bytes())
    decision = json.loads((DATA / key / "selection.json").read_bytes())
    if (
        site["gds"] != decision["gds_sha256"]
        or site["extent_nm"] != [202080, 154980]
        or site["height_nm"] != 3780
        or site["layout"] != key
    ):
        raise ValueError("mixed timing and placement")
    outcomes = decision["outcomes"]
    choice = (
        outcomes["development"]["add_search"]["selected"]
        if key == "area"
        else outcomes["prospective"]["add_search"]
    )
    if (
        choice["target"] != 6
        or choice["stimulus"] != [62, 1, 63, 1]
        or [c["lane"] for c in choice["paths"]] != [2, 7, 4, 5]
    ):
        raise ValueError("changed pair")
    mask = defaultdict(int)
    for path in choice["paths"]:
        for _, _, _, end in path["path"]:
            mask[end.split("/")[0]] |= 1 if path["lane"] in (2, 7) else 2
    cells = site["cells"]
    if set(mask) - {c[0] for c in cells}:
        raise ValueError("unplaced path")
    # Ninety nanometres per pixel. Every gate is visible at print resolution.
    w, h = 202080 // 90 + 1, 154980 // 90 + 1
    pixels = [bytearray([249, 250, 251]) * w for _ in range(h)]
    stats = Counter()
    for name, _, x, y, width, _ in cells:
        if not (0 <= x < x + width <= 202080 and 0 <= y < y + 3780 <= 154980):
            raise ValueError("outside tile")
        m = mask.get(name, 0)
        stats[m] += 1
        color = bytes(COLORS[m])
        inset = 1 if m else 3
        x0, x1 = round(x / 90) + inset, round((x + width) / 90) - inset
        for row in range(h - round((y + 3780) / 90) + inset, h - round(y / 90) - inset):
            pixels[row][3 * x0 : 3 * x1] = color * (x1 - x0)
    if not all(stats[n] for n in COLORS) or any(len(line) != w * 3 for line in pixels):
        raise ValueError("cell census")
    header = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b"".join(b"\0" + r for r in pixels)
    print(key, "background, Direct, Select, shared", *(stats[n] for n in range(4)))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    for key in ("area", "area3"):
        path = BASE / ("decision-" + key + ".png")
        image = plot(key)
        if args.check:
            if path.read_bytes() != image:
                raise ValueError("placement image drift")
        else:
            path.write_bytes(image)
