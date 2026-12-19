"""Independently check every support cell and both square-area bounds."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from characterization.shuttle27 import process
from manufacturing.density import stream
from manufacturing.devices.sources import GDS
from manufacturing.panels.carrier import inputs as i
from manufacturing.records import digest, require

SCAN = i.HERE / "scan.cpp"


def build(folder):
    prog = Path(folder) / "scan"
    subprocess.run(
        ["c++", "-std=c++17", "-O2", "-Wall", "-Werror", str(SCAN), "-o", str(prog)],
        check=True,
    )
    return prog


def scan(prog, rects, shape, h, s):
    w, v = shape
    msg = f"{w} {v} {s} {h} {len(rects)}\n" + "".join(
        f"{x} {y} {right} {top}\n" for x, y, right, top in rects
    )
    return subprocess.check_output([str(prog)], input=msg.encode(), timeout=300)


def check(mode, rects, step, stored, prog):
    nrow = 155400 // step
    ncol = 202500 // step
    size = (ncol + 7) // 8
    require(
        stored["gds"] == i.GDS[mode]
        and stored["step_nm"] == step
        and [nrow, ncol] == stored["mask_shape"],
        "grid dimensions",
    )
    data = []
    for side, pin in zip((1000, 3500), stored["support_sha256"], strict=True):
        raw = scan(prog, rects, (202080, 154980), step, side)
        require(
            len(raw) == size * nrow and hashlib.sha256(raw).hexdigest() == pin,
            "different support bitmap",
        )
        data.append(int.from_bytes(raw, "little"))
    a, b = data
    both = (a | b).bit_count() * step**2
    large = b.bit_count() * step**2
    # Scale the two weights to a common integer denominator.
    # Expanding by the L1 diamond adds four strips plus four triangles.
    base = 5026017600 if mode == "four" else 5074340475
    little_area = 1000000
    big_area = 12250000
    little_halo = 1928200
    big_halo = 15278200
    denominator = little_halo * big_halo
    excess = (both - large) * little_area * big_halo + large * big_area * little_halo
    total = base + (excess + denominator - 1) // denominator
    need = 10961425440 - total
    require(
        stored["drawn_nm2"] == base
        and stored["large_nm2"] == large
        and stored["union_nm2"] == both
        and stored["total_upper_nm2"] == total
        and stored["shortfall_lower_nm2"] == need
        and stored["strictly_below"] is (need > 0),
        "different area bound",
    )
    return nrow * ncol * 2


def main():
    report = json.loads((i.HERE / "bounds.json").read_bytes())
    require(
        report["physical"] is report["approved"] is report["integrated"] is False
        and report["source"] == i.PIN
        and report["sides_nm"] == [1000, 3500]
        and report["diameter_nm"] == 420
        and report["goal_nm2"] == 10961425440,
        "claim or geometry changed",
    )
    count = 0
    with tempfile.TemporaryDirectory() as folder:
        exe = build(folder)
        for mode in ("four", "exchange4"):
            raw = process.inputs(mode)[1][GDS]
            require(digest(raw) == i.GDS[mode], "wrong block")
            rects = stream.boxes(raw)  # Repeated shapes need no special case.
            for h in (20, 10):
                count += check(mode, rects, h, report["bounds"][mode][str(h)], exe)
    print("Audited", count, "support cells in eight masks")


if __name__ == "__main__":
    main()
