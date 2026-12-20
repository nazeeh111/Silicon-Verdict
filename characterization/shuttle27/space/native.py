"""Challenge the local placement screen with the upstream multiplexer placer."""

import argparse
import json
import sys
from pathlib import Path

from manufacturing.records import formatted, require

from .. import inputs
from . import model as m
from . import slots


def compare(placer, slot):
    require(
        placer.pgrid.keys() == m.FIXED
        and placer.pgrid_free == m.GRID - m.FIXED
        and placer.mux_missing == m.MISSING,
        "carrier assumptions",
    )
    page, drawing, _ = m.read()
    report = json.loads(m.OUTPUT.read_bytes())
    require(report["source"] == page, "wrong dated capture")
    require(
        all(placer.p2l(*p) == slots.selector(*p) for p in m.GRID), "different selector"
    )
    for x, y, mux, block, select in slots.candidates():
        require(
            placer.l2p(mux, block) == (x, y) and (mux << 5) | block == select,
            "invalid 10-bit selector",
        )
    for (x, y), (_, mux, block) in slots.controls().items():
        require(placer.l2p(mux, block) == (x, 23 - y), "wrong system marker")
    checked = 0

    def legal(name, mask):
        nonlocal checked
        placer.pgrid_free = set(mask)
        w, h = map(int, name.split("x"))
        mod = slot(placer, {"name": "geometry", "width": w, "height": h})
        native = {}
        for x, y in m.GRID:
            checked += 1
            if placer._site_suitable(mod, x, y):
                native[x, y] = frozenset(placer._sites_for_module(mod, x, y))
        require(native == m.anchors(mask, name), "different native footprints")
        return native

    # Positive and negative controls. Also check horizontal choices even
    # though the tool tree has no digital 2x1 DEF for this technology.
    for name in (*m.SIZES, "2x1"):
        full = legal(name, m.GRID - m.FIXED)
        require(full and not legal(name, set()), "grid control")
        print(name, len(full), "anchors with only ROM and factory fixed")
    inspected = 0
    for key, case in report["orientations"].items():
        hx, vy = key.split("-x-")
        grid = m.orient(drawing, hx == "reverse", vy == "reverse-y")
        # Use the upstream mask for the digital cells eligible to move.
        native_singles = legal("1x1", m.GRID - m.FIXED)
        free = {p for p in native_singles if grid[p] == "F"}
        move = {p for p in native_singles if grid[p] == "R"}
        require((free, move) == m.masks(grid), "different exchange eligibility")
        for name in m.SIZES:
            fixed = legal(name, free)
            relaxed = legal(name, free | move)
            require(
                len(set(fixed.values()))
                == case["results"]["1*" + name]["fixed_footprints"],
                "fixed set",
            )
            for n in (1, 2):
                r = case["results"][f"{n}*{name}"]
                witness = r["example"]
                require(witness is not None, "conditional witness missing")
                placements = [tuple(p) for p in witness["anchors"]]
                sources = [tuple(a) for a, b in witness["reserved_moves"]]
                dest = [tuple(b) for a, b in witness["reserved_moves"]]
                require(
                    len(set(sources))
                    == len(set(dest))
                    == len(dest)
                    == r["minimum_moves"]
                    and set(sources) <= move
                    and set(dest) <= free,
                    "invalid moves",
                )
                usable = (free - set(dest)) | set(sources)
                require(all(p in relaxed for p in placements), "unusable anchor")
                require(
                    len(placements) == n
                    and len({placer.p2l(*p)[0] for p in placements}) == n,
                    "branch collision",
                )
                # Temporarily occupy each placement. Later choices have to
                # pass the official predicate with prior cells removed.
                for p in placements:
                    now = legal(name, usable)
                    require(p in now, "invalid combined move")
                    usable = usable - now[p]
                inspected += 1
    require(inspected == 24, "scope")
    return checked, inspected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="restore checked public carrier sources if missing",
    )
    args = parser.parse_args()
    inputs.sources(args.fetch)
    require(formatted(m.calculate()) == m.OUTPUT.read_bytes(), "primary result changed")
    public = inputs.DATA / "mux"
    sys.path.insert(0, str(public / "py"))
    import tt

    require(
        Path(tt.__file__).resolve() == (public / "py/tt/__init__.py").resolve(),
        "unrelated placer",
    )
    cfg = tt.TinyTapeout.get_config(str(public / "cfg" / inputs.CFG))
    base = tt.ModulePlacer(cfg, inputs.DATA / "shuttle/modules.test.yaml")
    tests, witnesses = compare(base, tt.ModuleSlot)
    print(
        tests,
        "anchor predicates and",
        witnesses,
        "example placements checked. Drawing only. HOLD",
    )


if __name__ == "__main__":
    main()
