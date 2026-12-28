"""A crossing may be anywhere between samples. Test the fixture's rail budget."""

from fractions import Fraction
from typing import NamedTuple

from bench.model import require

from .. import analysis, collect, fixture, selector
from .. import protocol as p


class Window(NamedTuple):
    low: Fraction
    midpoint: Fraction
    high: Fraction


def window(raw, cfg):
    """Exact pJ on the qualified integer fixture grid, interpolating power."""
    require(cfg["source"] == p.SIM, "synthetic only")
    c = cfg["calibration"]
    spec = c["energy"]
    rows = [line.split(b",") for line in raw.splitlines()[1:]]
    dt = c["max_sample_ps"]
    require(
        all(int(r[0]) == j * dt for j, r in enumerate(rows))
        and spec["start_ps"] % dt == spec["stop_ps"] % dt == 0,
        "need aligned fixture grid",
    )
    threshold = c["threshold_mv"]
    right = next(j for j, r in enumerate(rows) if int(r[1]) > threshold)
    require(
        right > 0
        and int(rows[right - 1][1]) < threshold - c["u_clock_mv"]
        and int(rows[right][1]) > threshold + c["u_clock_mv"],
        "need adjacent crossing samples",
    )
    start = right - 1 + spec["start_ps"] // dt
    stop = right - 1 + spec["stop_ps"] // dt
    require(0 <= start < stop < len(rows) - 1, "missing rail boundary")
    power = [int(r[-2]) * int(r[-1]) for r in rows[start : stop + 2]]
    # x is the fraction of one sample interval elapsed since the last low.
    # Moving the window adds power at its end and removes power at its start.
    area = sum(power[1:-2]) + Fraction(power[0] + power[-2], 2)
    a = power[-2] - power[0]
    b = power[-1] - power[1]

    def energy(x):
        return Fraction(dt, 10**9) * (area + a * x + Fraction(b - a, 2) * x**2)

    values = [energy(0), energy(1)]
    if a * b < 0:
        values.append(energy(Fraction(a, a - b)))
    return Window(min(values), energy(Fraction(1, 2)), max(values))


def stress(raw):
    """Change three current samples on the fixed E fixture, in memory only."""
    offsets = {b"193000": 150, b"219500": -25, b"395000": 50}
    lines = raw.splitlines(keepends=True)
    for j, line in enumerate(lines):
        t = line.partition(b",")[0]
        if t in offsets:
            prefix, _, current = line.rpartition(b",")
            lines[j] = prefix + b",%d\n" % (int(current) + offsets.pop(t))
    require(not offsets, "fixture grid changed")
    return b"".join(lines)


def subtract(active, held):
    """Allow the two unobserved crossing positions to vary independently."""
    return Window(
        active.low - held.high,
        active.midpoint - held.midpoint,
        active.high - held.low,
    )


def rehearse(mode):
    require(mode in selector.MODES, "E layout only")
    cfg = fixture.settings(mode)
    plan = p.plan(cfg)
    require(plan["schema"] == p.SELECTOR and cfg["source"] == p.SIM, "synthetic E only")
    rows, windows = [], {}
    for index, event in enumerate(plan["events"]):
        raw = fixture.make_trace(cfg, event, plan)
        baseline = collect.observe(event, plan, raw)
        rows.append({"index": index, **baseline})
        if event[0] != "sample":
            continue
        changed = stress(raw)
        require(
            collect.observe(event, plan, changed) == baseline, "observation changed"
        )
        flat, shaped = window(raw, cfg), window(changed, cfg)
        require(
            flat.low == flat.high == shaped.midpoint
            and float(flat.midpoint) == baseline["rail_pj"],
            "midpoint mismatch",
        )
        key = tuple(event[1:])
        require(key not in windows, "duplicate sample")
        windows[key] = shaped

    report = analysis.summarize(plan, rows)
    allowance = 2 * Fraction(str(cfg["calibration"]["energy"]["u_pj"]))
    bounds = {}
    pairs = failures = outside = 0
    for case, record in report["cases"].items():
        for arm, rail in record["rail"].items():
            for level in rail["levels"]:
                period = level["request_ps"]
                for rep in range(cfg["repeats"]):
                    active = windows.pop((int(case), arm, rep, period))
                    held = windows.pop((int(case), arm + "_held", rep, period))
                    delta = subtract(active, held)
                    # Every repeat of each arm has the same interval in this fixture.
                    require(bounds.setdefault(arm, delta) == delta, "nonuniform pair")
                    require(
                        abs(float(delta.midpoint) - level["mean_active_minus_held_pj"])
                        < 1e-12,
                        "paired midpoint mismatch",
                    )
                    pairs += 1
                    outside += (
                        max(delta.midpoint - delta.low, delta.high - delta.midpoint)
                        > allowance
                    )
                failures += level["pairs"] - level["both_words_correct"]
    require(not windows and pairs, "incomplete pairing")
    return {
        "schema": "sv-selector-rail-sensitivity-1",
        "source": p.SIM,
        "decision": "HOLD",
        "device_verified": False,
        "approved": False,
        "physical_claim": False,
        "lane_attribution": False,
        "layout": mode,
        "pretest": report["pretest"],
        "events": len(rows),
        "pairs": pairs,
        "pairs_with_word_error": failures,
        "paired_allowance_pj": float(allowance),
        "stress_pairs_beyond_allowance": outside,
        "whole_rail_pj": {
            arm: dict(zip(Window._fields, map(float, span), strict=True))
            for arm, span in bounds.items()
        },
    }
