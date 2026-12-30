"""A check on the sampler-independent limit and the programming-grid phase.

This sensitivity calculation uses already visible stage 108 results. A
femtosecond here is an integer unit in reported model output, not precision
assigned to an instrument.
"""

import argparse
from collections import Counter
from fractions import Fraction
from itertools import combinations_with_replacement, pairwise
from pathlib import Path

from . import audit, examples, sheets, solve
from .records import Grid, Protocol, parse, predict, require

TOTAL = 1 << 65
FILE = Path(__file__).with_name("phase.json")


def split(pairs, offset):
    # Search over integer tick numbers, after removing the instrument's
    # arbitrary phase. All thresholds in this example lie inside its range.
    windows = Counter()
    for path, weight in pairs:
        limits = tuple(
            ((lo - offset + 999) // 1000, (hi - offset) // 1000) for lo, hi in path
        )
        if all(a <= b for a, b in limits):
            windows[limits] += weight
    lefts = {a for path in windows for a, _ in path}
    require(lefts and min(lefts) > 0, "program range")
    # Search left endpoints, the opposite compression from the main solver.
    best = 0
    for a, b in combinations_with_replacement(lefts, 2):
        value = sum(
            w
            for path, w in windows.items()
            if all(lo <= a <= hi or lo <= b <= hi for lo, hi in path)
        )
        best = max(best, value)
    return best


def run():
    cases = parse(examples.encode(examples.adder()))
    p = Protocol(Grid(), reversal=True, delivery=27000)
    c = [predict(t, p) for t in cases]
    # The reader's 2 ps expansion alone gives this bound, even as sample
    # pitch tends to zero. Recompute on a hypothetical 1 fs grid as well.
    setups = []
    for step in (1000, 1):
        run = Protocol(Grid(first=step, step=step), reversal=True, delivery=27000)
        a = solve.optimize(c, run, 2)
        members = audit.check(c, run, 2, a)
        setups.append(
            {
                "step_fs": step,
                "points_fs": a.points,
                "weight": a.value,
                "active": sorted(members),
                "last_error_fs": a.tolerance,
                "fraction": str(Fraction(a.value, TOTAL)),
            }
        )
    bank = solve.universe(c, Grid(first=1, step=1), 27000)
    cuts = sorted(
        {0, 1000}
        | {z % 1000 for seq, _ in bank.values() for a, b in seq for z in (a, b + 1)}
    )
    regions = []
    catalog = audit.inputs(c, p)
    for left, stop in pairwise(cuts):
        v = split(bank.values(), left)
        for offset in {left, stop - 1}:
            grid = Grid(first=1000 + offset)
            other = audit.eligible(catalog, grid, 27000)
            require(
                audit.possible(other, 2, v) and not audit.possible(other, 2, v + 1),
                "incorrect phase upper bound",
            )
        if regions and regions[-1]["weight"] == v:
            regions[-1]["last_fs"] = stop - 1
        else:
            regions.append(
                {
                    "first_fs": left,
                    "last_fs": stop - 1,
                    "weight": v,
                    "fraction": str(Fraction(v, TOTAL)),
                }
            )
    require(sum(r["last_fs"] - r["first_fs"] + 1 for r in regions) == 1000, "gap")
    direct = (44815000, 45202000)
    no_sample = solve.universe(c, p.grid, 27000)
    require(not audit.support(no_sample, direct), "old plan unexpectedly qualifies")
    return {
        "schema": "silicon-verdict-phase-limit-1",
        "evidence": "retrospective_setup_model",
        "decision": "HOLD",
        "physical": False,
        "measurements": 0,
        "approved": False,
        "combined_error_fs": 27000,
        "old_settings_fs": direct,
        "old_hits": 0,
        "settings": 2,
        "phase_cells": len(cuts) - 1,
        "all_1000_offsets": regions,
        "step_comparison": setups,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    opts = cli.parse_args()
    report = sheets.packed(run())
    if opts.record:
        with FILE.open("xb") as stream:
            stream.write(report)
    require(FILE.read_bytes() == report, "changed phase result")
    print(report.decode())


if __name__ == "__main__":
    main()
