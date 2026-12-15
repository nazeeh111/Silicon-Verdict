"""Reduce a digitized *pair* at a declared voltage threshold. Never use a setpoint as data."""

import csv
import itertools
import math
from dataclasses import dataclass
from decimal import Context, Decimal, DecimalException, Inexact, localcontext

from .model import number, require


@dataclass(frozen=True)
class Pair:
    lower_ps: float
    upper_ps: float
    rail_pj: float | None


def _time(text):
    # CSV times are decimal, even at a long absolute time base. The calibration
    # and setpoints use the decimal spelling of their parsed JSON numbers.
    v = Decimal(str(text))
    require(v.is_finite(), "nonfinite scope sample")
    return v


def _outward(t, direction):
    """Retain the public float format without narrowing the time bracket."""
    x = float(t)
    require(math.isfinite(x), "unrepresentable period bound")
    y = Decimal.from_float(x)
    if (direction < 0 and y > t) or (direction > 0 and y < t):
        x = math.nextafter(x, direction)
    return x


def _integral(rows, first_edge, spec):
    """Trapezoid integral of power, clipped at both boundaries with linear interpolation."""
    start = first_edge + _time(spec["start_ps"])
    stop = first_edge + _time(spec["stop_ps"])
    require(rows[0][0] <= start < stop <= rows[-1][0], "incomplete energy window")
    area = 0
    for (t0, _, v0, i0), (t1, _, v1, i1) in itertools.pairwise(rows):
        lo, hi = max(start, t0), min(stop, t1)
        if hi > lo:
            y0, y1 = v0 * i0, v1 * i1
            # Convert only relative durations to floating point for energy.
            dt = float(t1 - t0)
            require(dt > 0, "unrepresentable sample spacing")
            mid_fraction = float(((hi - t0) + (lo - t0)) / 2) / dt
            area += float(hi - lo) * (y0 + (y1 - y0) * mid_fraction)
    require(number(area), "nonfinite energy")
    return area / 1e9  # ps · mV · µA -> pJ


def _plateau(rows, start, stop, high, c):
    """Require one uninterrupted, uncertainty-qualified plateau per logic level."""
    dv = c["u_clock_mv"]
    bound = c["high_min_mv"] + dv if high else c["low_max_mv"] - dv
    first = last = None
    for index in range(start, stop):
        v = rows[index][1]
        if v >= bound if high else v <= bound:
            if first is None:
                first = index
            elif index != last + 1:
                raise ValueError("interrupted clock plateau")
            last = index
    limit = c["min_high_ps" if high else "min_low_ps"]
    require(
        first is not None
        and rows[last][0] - rows[first][0] - _time(c["u_ps"]) >= _time(limit),
        "runt pulse or incomplete guard",
    )


def pair(path, calibration, requested_ps=None, energy_plan=None):
    """requested_ps=None denotes an independent calibration reference."""
    try:
        # Work independently of caller context and fail on inexact time
        # arithmetic instead of adding a permissive comparison epsilon.
        with localcontext(Context(prec=80)) as ctx:
            ctx.traps[Inexact] = True
            return _read(path, calibration, requested_ps, energy_plan)
    except DecimalException as error:
        raise ValueError("invalid or inexact clock timestamp") from error


def _read(path, c, requested_ps, energy_plan):
    energy = energy_plan is not None
    header = ["time_ps", "clk_mv"] + (["vdd_mv", "current_ua"] if energy else [])
    with path.open(newline="", encoding="ascii") as stream:
        reader = csv.reader(stream, strict=True)
        require(next(reader, []) == header, "wrong trace columns")
        rows = []
        for row in reader:
            require(len(row) == len(header), "ragged trace")
            values = [_time(row[0]), *map(float, row[1:])]
            require(all(map(number, values[1:])), "nonfinite scope sample")
            if energy:
                require(
                    values[2] > 0
                    and abs(values[2] - energy_plan["voltage_mv"]) + c["u_mv"]
                    <= energy_plan["tolerance_mv"],
                    "rail out of range",
                )
            rows.append(values)
    require(
        len(rows) >= 9 and max(r[0].copy_abs() for r in rows) <= 10**13, "trace window"
    )
    threshold, dv = c["threshold_mv"], c["u_clock_mv"]
    require(max(rows[0][1], rows[-1][1]) + dv <= c["low_max_mv"], "clock not idle low")
    spacing = _time(c["max_sample_ps"])
    crosses = []
    last, high = 0, False
    for i, row in enumerate(rows):
        t, y = row[:2]
        require(c["min_clock_mv"] + dv <= y <= c["max_clock_mv"] - dv, "clock swing")
        if i:
            require(0 < t - rows[i - 1][0] <= spacing, "clock sample spacing")
        if abs(y - threshold) <= dv:
            # Two consecutive uncertain samples can conceal a reversal even
            # when their bounding samples are on opposite sides.
            require(i == last + 1, "ambiguous threshold excursion")
            continue
        next_high = y > threshold
        if next_high != high:
            crosses.append((rows[last][0], t, i))
        elif i and last != i - 1:
            raise ValueError("ambiguous threshold excursion")
        last, high = i, next_high
    require(len(crosses) == 4, "expected exactly two clock pulses")
    a, b, d, e = crosses
    u = _time(c["u_ps"])
    # A single full-swing sample does not establish the high or low time.
    # Check the independent reference as well as requests and guards.
    cuts = [0, a[2], b[2], d[2], e[2], len(rows)]
    for j, (start, stop) in enumerate(itertools.pairwise(cuts)):
        _plateau(rows, start, stop, j % 2 == 1, c)

    lower = d[0] - a[1] - u
    upper = d[1] - a[0] + u
    require(0 < lower < upper, "period uncertainty")
    if requested_ps is None:
        ref = _time(c["reference_ps"])
        du = _time(c["reference_u_ps"])
        require(lower <= ref + du and upper >= ref - du, "reference clock mismatch")
    else:
        request = _time(requested_ps)
        tol = _time(c["tolerance_ps"])
        require(
            lower >= _time(c["min_period_ps"])
            and request - tol <= lower <= upper <= request + tol,
            "period outside qualified envelope",
        )

    rail = None
    if energy:
        spec = c["energy"]
        origin = (a[0] + a[1]) / 2
        require(
            origin + _time(spec["stop_ps"]) > e[1], "energy window misses trailing edge"
        )
        rail = _integral(rows, origin, spec)
    a = _outward(lower, -math.inf)
    b = _outward(upper, math.inf)
    require(0 < a < b and math.isfinite(b), "unrepresentable period")
    return Pair(a, b, rail)
