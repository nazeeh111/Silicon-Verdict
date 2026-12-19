"""Sum over complete, continuously translated windows and allow an arbitrary area edit."""

import argparse
from itertools import accumulate

from asic.recurrence import archives
from manufacturing.records import digest, formatted, require

from . import grid, observe
from . import inputs as src
from . import recount as rc

PINS = {
    "26b": "33bdf6d37fe23c3d7e19343ec67e49eed01f7531ae830c10c770acd66fa43ff3",
    "27a": "e4d915646df53fd42e75cc48337a11c3900c221445f7e0425736782d3b623c48",
}
STAGE = "process-layout-envelope"
REVISED = "75cc32c821831cbf7100a1aa799297bfe7eb770481f1865df563cc3fc505d1a1"
SOURCE = "eeebefb043b93f1c0d95df84ac37d8161ce4af26"
OUT = rc.BASE / "decisions.json"


def rectangle(rows):
    values = [[0] * (len(rows[0]) + 1)]
    for row in rows:
        values.append(
            [a + b for a, b in zip(values[-1], accumulate(row, initial=0), strict=True)]
        )

    def count(a, b, c, d):
        return values[d][c] + values[b][a] - values[d][a] - values[b][c]

    return count


def translate(cells, span):
    """The variable lower-left corner falls in [i,i+1] x [j,j+1].

    Keep the lexicographically first (row,column) anchor at ties. Closed
    cells cover the right and upper bounds of the nominal die.
    """
    count = rectangle(cells)
    height, width = len(cells), len(cells[0])
    require(1 < span < min(width, height), "window extent")
    inside = outside = lower = upper = None
    for j in range(height - span + 1):
        for i in range(width - span + 1):
            v = count(i, j, i + span, j + span)
            if lower is None or v < lower[0]:
                lower = [v, i, j]
            if upper is None or v > upper[0]:
                upper = [v, i, j]
            if i < width - span and j < height - span:
                lo = count(i + 1, j + 1, i + span, j + span)
                hi = count(i, j, i + span + 1, j + span + 1)
                if inside is None or lo < inside[0]:
                    inside = [lo, i, j]
                if outside is None or hi > outside[0]:
                    outside = [hi, i, j]
    return {
        "interior": inside,
        "exterior": outside,
        "grid_min": lower,
        "grid_max": upper,
        "domains": (height - span) * (width - span),
        "anchors": (height - span + 1) * (width - span + 1),
    }


def price(lower, upper, lattice_low, lattice_high, area, a, b, omitted=0):
    """Bound each side separately in integer nm². Strict pass excludes equality."""
    require(
        0 <= lower <= lattice_low <= lattice_high <= upper and omitted >= 0,
        "window order",
    )
    require(area * a % 100 == area * b % 100 == 0, "reference grid")
    lo = area * a // 100
    hi = area * b // 100
    slack = min(lower - lo, hi - upper - omitted)
    # For a lower-side counterexample take even the largest possible reading
    # at the smallest known grid point. Reverse the inequality on the high side.
    example = min(lattice_low + omitted - lo, hi - lattice_high)
    guaranteed = (slack - 1) // rc.TILE if slack > 0 else None
    breaks = max(0, (example + rc.TILE - 1) // rc.TILE)
    amount = 2 * rc.TILE
    return {
        "nm2": area,
        "lower_limit": lo,
        "upper_limit": hi,
        "base_margin": slack,
        "budget": amount,
        "after_lower": max(0, lower - amount),
        "after_upper": min(area, upper + omitted + amount),
        "two": "certified"
        if slack > amount
        else "counterexample"
        if breaks <= 2
        else "unresolved",
        "certified_tiles": guaranteed,
        "first_witness_at_most": breaks,
    }


def decide(rows, omitted=0):
    extrema = translate(rows, 80)
    total = sum(map(sum, rows))
    area = len(rows) * len(rows[0]) * grid.PITCH**2
    local = price(
        *(extrema[k][0] for k in ("interior", "exterior", "grid_min", "grid_max")),
        rc.LOCAL,
        25,
        75,
        omitted,
    )
    die = price(total, total, total, total, area, 35, 60, omitted)
    decisions = {die["two"], local["two"]}
    limit = die["certified_tiles"], local["certified_tiles"]
    return {
        "retained_nm2": total,
        "unknown_upper_nm2": omitted,
        "extrema": extrema,
        "global": die,
        "local": local,
        "certified_tiles": None if None in limit else min(limit),
        "two": "certified"
        if decisions == {"certified"}
        else "counterexample"
        if "counterexample" in decisions
        else "unresolved",
    }


def validate_grid(data, old, role, follow=False):
    rows = data["cells_nm2"]
    w, h = observe.TARGET[role]
    unit = grid.PITCH
    require(
        data["pitch_nm"] == unit == 10000
        and len(rows) * unit == h
        and all(
            len(row) * unit == w
            and all(type(x) is int and 0 <= x <= unit**2 for x in row)
            for row in rows
        ),
        "cell contents",
    )
    file = "enclosure.md" if follow else "continuous.md"
    require(
        data["plan"] == digest((src.HOME / file).read_bytes())
        and data["coarse"] == grid.LOCK[role],
        "different measurement basis",
    )
    count = rectangle(rows)
    for info, (q, v) in zip(data["statistics"], old["tiles"], strict=True):
        n = count(*(x // unit for x in q))
        if follow:
            require(n == info[1] and v[-1] == info[2], "enclosure block")
        else:
            require(
                n == info["area"] + info["difference"] and info["area"] == v[-1],
                "coarse block",
            )
    return rows


def full(role, raw=False, fetch=False):
    old = rc.catalog(role, raw, fetch)
    data = rc.receipt(role, PINS[role], raw, fetch, True)
    require(data["schema"] == "sv-27a-density-grid-1", "map schema")
    rows = validate_grid(data, old, role)
    stats = data["statistics"]
    nonrect = sum(any(z["non_orthogonal"]) for z in stats)
    disagreements = sum(z["mismatches"] for z in stats)
    gap = sum(z["difference"] for z in stats)
    peak = max(z["max_residual_micro_nm2"] for z in stats)
    exact = not (nonrect or disagreements or any(z["difference"] for z in stats))
    require(exact is data["exact"], "admission changed")
    report = {
        "nonrectangular_blocks": nonrect,
        "cell_mismatches": disagreements,
        "net_difference_nm2": gap,
        "max_residual_micro_nm2": peak,
        "status": "admitted" if exact else "withheld",
        "cells": len(rows) * len(rows[0]),
        "analysis": decide(rows) if exact else None,
    }
    if exact:
        require(
            report["analysis"]["retained_nm2"] == old["totals_nm2"][-1],
            "die total changed",
        )
    return report


def followup(raw, fetch):
    dest = rc.BASE / "27a"
    require(
        digest((dest / (STAGE + ".json")).read_bytes()) == REVISED, "follow-up receipt"
    )
    entries, pin = archives.read(STAGE, ["enclosure.json"], root=dest, prefix=rc.PREFIX)
    data = entries["enclosure.json"]
    require(
        pin["manifest"]["head_sha"] == SOURCE
        and pin["manifest"]["files"]
        == {rc.PREFIX + "enclosure.json": digest(formatted(data))}
        and data["source"] == rc.source("27a")
        and data["role"] == "27a"
        and data["schema"] == "sv-27a-envelope-1"
        and data["physical"] is data["approved"] is data["project_present"] is False,
        "measurement scope",
    )
    if raw or fetch:
        archives.raw(pin, STAGE, fetch)
    old = rc.catalog("27a")
    rows = validate_grid(data, old, "27a", True)
    require(
        all(
            len(k) == 64 and 0 < area2 <= 2 * observe.area(q)
            for k, (q, area2) in data["omitted"].items()
        ),
        "shape bound",
    )
    area = sum(z for q, z in data["omitted"].values())
    require(data["area2"] == area, "omitted area")
    result = decide(rows, (area + 1) // 2)
    result["distinct_omissions"] = len(data["omitted"])
    return result


def audit(raw=False, fetch=False):
    base = {role: full(role, raw, fetch) for role in src.OPTIONS}
    return {
        "schema": "sv-wrapper-enclosure-audit-1",
        "physical": False,
        "approved": False,
        "project_present": False,
        "area_nm2": rc.TILE,
        "original": base,
        "separate_27a": followup(raw, fetch),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--record", action="store_true")
    a = p.parse_args()
    result = audit(a.raw, a.fetch)
    body = formatted(result)
    if a.record:
        require(a.raw or a.fetch, "verify raw archives before retention")
        with OUT.open("xb") as f:
            f.write(body)
    require(OUT.read_bytes() == body, "outcome drift")
    print(
        "AUDITED",
        digest(body),
        result["original"]["27a"]["status"],
        result["separate_27a"]["two"],
    )
