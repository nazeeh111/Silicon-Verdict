"""Validate all anchors and paired examples using the upstream layout and placer."""

import argparse
import json
import os
import sys
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import formatted, require

from . import layout as m
from . import sources as s


def tool(fetch=False):
    s.restore(fetch)
    mux = s.CACHE / "mux"
    require(
        not any(os.environ.get(k) for k in ("TT_MODULES", "TT_CONFIG")),
        "remove grid overrides",
    )
    sys.path.insert(0, str(mux / "py"))
    import tt

    require(
        Path(tt.__file__).resolve() == (mux / "py/tt/__init__.py").resolve(),
        "different placer",
    )
    return tt


def sources(tt):
    test = s.CACHE / "shuttle/modules.test.yaml"
    config = s.CACHE / "mux/cfg" / s.CFG
    platform = tt.TinyTapeout(str(config.resolve()), str(test.resolve()))
    cfg = platform.cfg
    require(
        (cfg.tt.grid.x, cfg.tt.grid.y) == (20, 28)
        and (platform.die.width, platform.die.height) == (5400000, 6450000),
        "wrong floorplan",
    )
    require(platform.layout.glb.block.pitch == 217440, "pitch")
    placer = platform.placer
    require(
        placer.pgrid.keys() == m.SYSTEM
        and placer.pgrid_free == m.GRID - m.SYSTEM
        and placer.mux_missing == m.INACTIVE,
        "system slots",
    )
    for pos in m.GRID:
        found = placer.p2l(*pos)
        require(
            found == m.selector(pos) and placer.l2p(*found) == pos, "selector mapping"
        )
    return platform


def check_shapes(tt, platform):
    import yaml

    references = yaml.safe_load(
        (s.CACHE / "tools/tech/ihp-sg13cmos5l/tile_sizes.yaml").read_bytes()
    )
    from decimal import Decimal

    for kind in m.TYPES:
        w, h = map(int, kind.split("x"))
        block = tt.Block(platform.layout, mw=w, mh=h, pg_vdd=True)
        template = [int(Decimal(v) * 1000) for v in references[kind].split()]
        require(template == [0, 0, block.width, block.height], "mismatched tile size")
    return len(m.TYPES)


def decode(placer, slot, positions, kind):
    w, h = map(int, kind.split("x"))
    placer.pgrid_free = set(positions) - m.SYSTEM
    mod = slot(placer, {"name": "screen", "width": w, "height": h, "pg_vdd": True})
    require(mod.pg_vdd_module == "tt_pg_1v5_ll_" + str(h), "gate module")
    result = {}
    for xy in m.GRID:
        if placer._site_suitable(mod, *xy):
            result[xy] = frozenset(placer._sites_for_module(mod, *xy))
    return result


def compare(placer, slot, sites):
    count = 0
    for kind in m.TYPES:
        for mask in (m.GRID, set(), sites, sites - {min(sites)}, m.GRID - sites):
            expect = m.fits(mask, kind)
            got = decode(placer, slot, mask, kind)
            require(got == expect, "disagreeing dimensions, cells or anchors")
            count += len(m.GRID)
    return count


def enumerate_mirrors(placer, slot, open_cells):
    """Independently count six and eight assignments by enumerating actual occupied masks."""
    tables = {}
    for kind in ("1x1", "2x2"):
        anchors = decode(placer, slot, open_cells, kind)
        pairs = []
        for (x, y), first in anchors.items():
            if x >= 10:
                continue
            second = anchors.get((19 - x, y))
            if second is None:
                continue
            l, r = placer.p2l(x, y), placer.p2l(19 - x, y)
            require(
                l[0] != r[0] and l[1] == r[1] and first.isdisjoint(second),
                "reflected positions",
            )
            used = sum(1 << (j * 20 + i) for i, j in first | second)
            pairs.append(((1 << l[0]) | (1 << r[0]), used))
        tables[kind] = pairs
    small = both = 0
    for (a, x), (b, y), (c, z) in combinations(tables["1x1"], 3):
        if (a | b | c).bit_count() != 6 or (x | y | z).bit_count() != 6:
            continue
        small += 1
        branches = a | b | c
        cells = x | y | z
        both += sum(
            not (branches & mask or cells & footprint)
            for mask, footprint in tables["2x2"]
        )
    return small, both


def example(table, combined):
    plan = table["mirrors"]
    small = plan["combined_example"]["small"] if combined else plan["six_example"]
    assignments = [(addr, 1) for pair in small for addr in pair]
    if combined:
        assignments.extend((addr, 2) for addr in plan["combined_example"]["large"])
    return assignments


def modules(assignments, *, width=None):
    header = (s.CACHE / "shuttle/modules.test.yaml").read_bytes()
    s.old.verify_bytes(header, s.snapshot()["files"]["shuttle/modules.test.yaml"])
    return header.rstrip() + assignment_rows(assignments, width=width)


def assignment_rows(assignments, *, width=None):
    """Project-owned part of the generator input, independent of downloaded files."""
    text = ""
    for address, size in assignments:
        mux, block = divmod(address, 32)
        text += f"\n  - name: 'trial{address}'\n    mux_id: {mux}\n    blk_id: {block}\n    width: {size if width is None else width}\n    height: {size}\n    pg_vdd: true"
    return (text + "\n").encode("ascii")


def witness(tt, platform, report, open_cells):
    cfg = (s.CACHE / "mux/cfg" / s.CFG).resolve()
    with TemporaryDirectory(dir=s.CACHE.parent, ignore_cleanup_errors=True) as tmp:
        path = Path(tmp) / "trial.yaml"
        for both in (False, True):
            tests = example(report, both)
            path.write_bytes(modules(tests))
            instance = tt.TinyTapeout(str(cfg), str(path.resolve()))
            actual = instance.placer
            require(
                len(actual.lgrid) == len(tests) + 2
                and len(actual.lgrid) == len(actual.pgrid),
                "different module count",
            )
            occupied = m.GRID - actual.pgrid_free - m.SYSTEM
            require(
                len(occupied) == (14 if both else 6) and occupied <= open_cells,
                "displaced cell",
            )
            for addr, size in tests:
                key = divmod(addr, 32)
                member = actual.lgrid[key]
                require(
                    member.name == "trial" + str(addr)
                    and member.width == member.height == size
                    and member.pg_vdd_module == f"tt_pg_1v5_ll_{size}",
                    "wrong module",
                )
            # Replay sequential placement in the already occupied screen.
            p = platform.placer
            p.pgrid_free = set(open_cells)
            for addr, size in reversed(tests):
                pos = p.l2p(*divmod(addr, 32))
                mod = tt.ModuleSlot(p, {"width": size, "height": size, "name": "trial"})
                require(p._site_suitable(mod, *pos), "sequential collision")
                p.pgrid_free -= set(p._sites_for_module(mod, *pos))
            require(open_cells - p.pgrid_free == occupied, "footprint order")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    args = p.parse_args()
    tt = tool(args.fetch)
    platform = sources(tt)
    dimensions = check_shapes(tt, platform)
    page, grid = m.read()
    free = {p for p, v in grid.items() if v == "F"}
    report = json.loads(m.SCREEN.read_bytes())
    require(
        formatted(m.estimate()[1]) == formatted(report) and report["capture"] == page,
        "changed report",
    )
    tests = compare(platform.placer, tt.ModuleSlot, free)
    counts = enumerate_mirrors(platform.placer, tt.ModuleSlot, free)
    require(
        counts
        == (report["mirrors"]["six_anchors"], report["mirrors"]["combined_anchors"]),
        "counts",
    )
    witness(tt, platform, report, free)
    print(
        tests,
        "anchor checks,",
        dimensions,
        "outline tests, six and eight placements",
        counts,
        "HOLD",
    )
    print(
        "::notice title=Expanded digital positions::"
        + json.dumps(
            {
                "checks": tests,
                "mirrors": counts,
                "configuration": s.CARRIER,
                "physical": False,
                "assigned": False,
                "decision": "HOLD",
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
