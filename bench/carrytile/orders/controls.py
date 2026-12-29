"""Retrospective control requirements for the two-order reversal experiment."""

import argparse
import json
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path

from asic.carrytile.bypass.design import write
from manufacturing.records import digest, formatted, require

from . import guards as g
from . import reference, ties
from . import schedule as s

LEVELS = g.LEVELS
FLOORS = (0, 1)
FILE = "controls.json"


def mass_at(group, level, ticks):
    return sum(group[i].mass for i in g.hits(group, level, ticks))


def retained(group, level, best):
    """Count every arithmetic tie that retains every original hit."""
    mass = best["maximum"]
    if not mass:
        return {"ticks": 0, "first_mass": 0, "center_mass": 0}
    count = 0
    for block in best["intervals"]:
        x, z = block["first_ps"], block["last_ps"]
        ids = g.hits(group, "arithmetic", (x, x))
        require(
            sum(group[i].mass for i in ids) == mass
            and ids == g.hits(group, "arithmetic", (z, z)),
            "changed tie interval",
        )
        # No new arithmetic hits are possible anywhere inside this
        # maximum. A new hit would give strictly greater coverage.
        lower = max(a.window(level)[0] for i in ids for a in group[i].pair)
        left = max(x, lower)
        if left <= z:
            count += z - left + 1
            require(mass_at(group, level, (left, left)) == mass, "lost full tie")
        if left > x:
            t = min(left - 1, z)
            require(mass_at(group, level, (t, t)) < mass, "missed full tie")
    first = best["intervals"][0]["first_ps"]
    center = best["center_ps"]
    return {
        "ticks": count,
        "first_mass": mass_at(group, level, (first, first)),
        "center_mass": mass_at(group, level, (center, center)),
    }


def taps(group, ids, ticks):
    """Count pairs with ambiguous or saturated reference prefixes."""
    totals = Counter()
    for i in ids:
        item = group[i]
        ambiguous = False
        saturated = False
        for l, (arm, t) in enumerate(zip(item.pair, ticks, strict=True)):
            snap = arm.snapshot(t)
            lo, hi = snap["taps_min"], snap["taps_max"]
            require(0 <= lo <= hi <= 16, "tap counts")
            totals[f"order{l}_{lo}_{hi}"] += item.mass
            ambiguous |= lo != hi
            saturated |= lo == hi and lo in (0, 16)
        totals["ambiguous_any"] += item.mass * int(ambiguous)
        totals["saturated_any"] += item.mass * int(saturated)
    return dict(totals)


def analysis(group, base):
    result = {}
    for kind, shared in (("common", True), ("separate", False)):
        row = {}
        first = ()
        previous = s.TOTAL
        for level in LEVELS:
            mass, ticks, ids = g.solve(group, level, shared)
            if level == "arithmetic":
                first = ticks
            fixed = mass_at(group, level, first)
            require(fixed <= mass <= previous, "nested tests")
            if not shared:
                require(mass >= result["common"][level]["mass"], "two-clock budget")
            previous = mass
            row[level] = {
                "mass": mass,
                "fraction": str(Fraction(mass, s.TOTAL)),
                "ticks_ps": list(ticks),
                "mass_without_retuning": fixed,
                "hits": ids,
                "taps": taps(group, ids, ticks),
            }
            if shared:
                survived = retained(group, level, base)
                require(
                    survived["first_mass"] == fixed
                    and bool(survived["ticks"])
                    == (mass > 0 and mass == base["maximum"])
                    and survived["ticks"] <= base["ticks"],
                    "tie count",
                )
                row[level]["original_optima"] = survived
        result[kind] = row
    return result


def compare(group, w, t, floor, original, data, ties_table):
    key = f"{w}/{t}/encode"
    base = ties.summary(
        [
            ties.interval(
                tuple(a["periods_fs"] for a in item.case["orders"]),
                item.mass,
                item.case,
            )
            for item in group
        ],
        False,
    )
    row = analysis(group, base)
    if floor == 0:
        require(base == ties_table["outcomes"][key]["uniform"], "tie reproduction")
    for kind, checks in row.items():
        a = checks["arithmetic"]
        source = (
            original["panels"][key]["tolerances_fs"]["25000"][kind]
            if floor == 0
            else data["observed"][key][str(floor)][kind]
        )
        require(
            a["mass"] == source["count" if not floor else "whole_count"]
            and a["ticks_ps"] == source["requests_ps"],
            "changed base optimum",
        )
    return {
        "first_ps": base["intervals"][0]["first_ps"] if base["maximum"] else None,
        "center_ps": base["center_ps"],
        "cases": len(group),
        **row,
    }


def example(group, best, full):
    (item,) = [x for x in group if x.case["a"] == x.case["q"] == x.case["c"] == 0]
    results = []
    for a, branch in zip(item.pair, item.case["orders"], strict=True):
        title = branch["mode"]
        results.append(
            {
                "mode": title,
                "arithmetic_fs": branch["periods_fs"],
                "control_fs": a.control,
                "targets_fs": list(a.targets),
                "peaks_fs": list(a.peaks),
                "taps_fs": list(a.taps),
                "full_setup_period_fs": 125_000_000
                - full[title + "-tt"]["unrestricted"]["setup_slack_fs"],
                "first": a.snapshot(best["first_ps"]),
                "center": a.snapshot(best["center_ps"]),
            }
        )
    return results


def groups():
    data = reference.read()
    inputs = s.read()
    for w, t in product(s.WIDTHS, s.CORNERS):
        _, panels, cases = s.count(w, t, "encode", inputs)
        full = g.population(panels, cases, t, data)
        for floor in FLOORS:
            yield (w, t, floor), g.restrict(full, floor), data[1]


def study():
    original = json.loads((s.ROOT / "results.json").read_bytes())
    detail = (s.ROOT / "positions.json").read_bytes()
    require(digest(detail) == ties.PINS["positions.json"], "position record")
    data = json.loads(detail)
    ties_table = json.loads((s.ROOT / "ties.json").read_bytes())
    rows = {}
    for (w, t, floor), group, views in groups():
        key = f"{w}/{t}/{floor}"
        row = compare(group, w, t, floor, original, data, ties_table)
        rows[key] = row
        print(
            key,
            *(
                level
                + "="
                + ",".join(row[k][level]["fraction"] for k in ("common", "separate"))
                for level in LEVELS
            ),
            flush=True,
        )
        if (w, t, floor) == (8, "tt", 0):
            sample = example(group, row, views)
    return {
        "schema": "sv-order-reference-test-1",
        "plan": reference.PLAN,
        "table": reference.TABLE,
        "evidence": "model_on_extracted_static_timing",
        "prospective": False,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "measurements": 0,
        "population": s.TOTAL,
        "static_fs": g.STATIC,
        "delivery_fs": g.JITTER,
        "panels": rows,
        "example": sample,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    body = formatted(study())
    if args.out:
        write(args.out, {FILE: body})
    require(((args.out or s.ROOT) / FILE).read_bytes() == body, "control comparison")
