"""Reduce a digitized *pair* at a declared voltage threshold. Never use a setpoint as data."""

import csv
from dataclasses import dataclass

from .model import number, require


@dataclass(frozen=True)
class Pair:
    lower_ps: float
    upper_ps: float
    rail_pj: float | None


def _integral(rows, first_edge, spec):
    """Trapezoid integral of power, clipped at both boundaries with linear interpolation."""
    start = first_edge + spec["start_ps"]
    stop = first_edge + spec["stop_ps"]
    require(rows[0][0] <= start < stop <= rows[-1][0], "incomplete energy window")
    area = 0
    for (t0, _, v0, i0), (t1, _, v1, i1) in zip(rows, rows[1:]):
        lo, hi = max(start, t0), min(stop, t1)
        if hi > lo:
            y0, y1 = v0 * i0, v1 * i1
            mid_fraction = ((hi + lo) / 2 - t0) / (t1 - t0)
            area += (hi - lo) * (y0 + (y1 - y0) * mid_fraction)
    require(number(area), "nonfinite energy")
    return area / 1e9  # ps · mV · µA -> pJ


def pair(path, calibration, requested_ps=None, energy_plan=None):
    """requested_ps=None denotes an independent calibration reference."""
    c = calibration
    energy = energy_plan is not None
    header = ["time_ps", "clk_mv"] + (["vdd_mv", "current_ua"] if energy else [])
    with path.open(newline="", encoding="ascii") as stream:
        reader = csv.reader(stream, strict=True)
        require(next(reader, []) == header, "wrong trace columns")
        rows = []
        for row in reader:
            require(len(row) == len(header), "ragged trace")
            values = list(map(float, row))
            require(all(map(number, values)), "nonfinite scope sample")
            if energy:
                require(values[2] > 0 and abs(values[2] - energy_plan["voltage_mv"]) +
                        c["u_mv"] <= energy_plan["tolerance_mv"], "rail out of range")
            rows.append(values)
    require(len(rows) >= 9 and max(abs(r[0]) for r in rows) <= 1e13, "trace window")
    threshold, dv = c["threshold_mv"], c["u_clock_mv"]
    require(max(rows[0][1], rows[-1][1]) + dv <= c["low_max_mv"], "clock not idle low")
    crosses = []
    last, high = 0, False
    for i, row in enumerate(rows):
        t, y = row[:2]
        require(c["min_clock_mv"] + dv <= y <= c["max_clock_mv"] - dv, "clock swing")
        if i:
            require(0 < t - rows[i - 1][0] <= c["max_sample_ps"], "clock sample spacing")
        if abs(y - threshold) <= dv:
            continue  # uncertainty band cannot locate an edge
        next_high = y > threshold
        if next_high != high:
            crosses.append((rows[last][0], t, i))
        elif i and last != i - 1:
            raise ValueError("ambiguous threshold excursion")
        last, high = i, next_high
    require(len(crosses) == 4, "expected exactly two clock pulses")
    a, b, d, e = crosses
    u = c["u_ps"]
    if requested_ps is not None:
        require(min(b[0] - a[1], e[0] - d[1]) - u >= c["min_high_ps"] and
                min(a[0] - rows[0][0], d[0] - b[1], rows[-1][0] - e[1]) - u >=
                c["min_low_ps"], "runt pulse or incomplete guard")
    for lo, hi in ((a, b), (d, e)):
        require(max(r[1] for r in rows[lo[2]:hi[2]]) >= c["high_min_mv"] + dv, "insufficient high")
    require(min(r[1] for r in rows[b[2]:d[2]]) <= c["low_max_mv"] - dv, "insufficient low")

    lower = d[0] - a[1] - u
    upper = d[1] - a[0] + u
    require(0 < lower < upper, "period uncertainty")
    if requested_ps is None:
        require(lower <= c["reference_ps"] + c["reference_u_ps"] and
                upper >= c["reference_ps"] - c["reference_u_ps"], "reference clock mismatch")
    else:
        require(lower >= c["min_period_ps"] and
                requested_ps - c["tolerance_ps"] <= lower <= upper <=
                requested_ps + c["tolerance_ps"], "period outside qualified envelope")

    rail = None
    if energy:
        spec = c["energy"]
        origin = (a[0] + a[1]) / 2
        require(origin + spec["stop_ps"] > e[1], "energy window misses trailing edge")
        rail = _integral(rows, origin, spec)
    return Pair(lower, upper, rail)
