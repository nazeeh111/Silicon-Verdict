"""Test the production CSV reader on independent, uniformly spaced samples."""

from fractions import Fraction as Q
from io import StringIO

from bench import trace
from manufacturing.records import require

from . import phase

OFFSETS = (Q(0), Q(5, 16))


class Trace:
    """Same CSV stream as on disk, without retaining a second raw archive."""

    def __init__(self, points, rail, pitch, shift):
        t = points[0][0] + shift
        samples = ["time_ps,clk_mv"]
        # Use the raw PWL values, not the five calculated crossing lists.
        intervals = iter(points)
        current = next(intervals)
        after = next(intervals)
        while t <= points[-1][0]:
            while after[0] < t:
                current, after = after, next(intervals)
            x, v = current
            y, w = after
            z = (v + (w - v) * (t - x) / (y - x)) * rail / 100
            # Test times on the fixed binary subgrids are exactly representable.
            text = str(float(t))
            require(Q(text) == t, "lost timestamp")
            samples.append(f"{text},{float(z)!r}")
            t += pitch
        self.csv = "\n".join(samples) + "\n"

    def open(self, **_):
        return StringIO(self.csv)


def settings(h, rail, tolerance):
    require(
        rail in phase.RAILS.values() and h in (Q(1000, k) for k in phase.RATES),
        "unknown test instrument",
    )
    return {
        "min_clock_mv": -rail * 15 // 100,
        "max_clock_mv": rail * 115 // 100,
        "threshold_mv": rail // 2,
        "u_clock_mv": rail // 100,
        "low_max_mv": rail // 5,
        "high_min_mv": 4 * rail // 5,
        "max_sample_ps": float(h),
        "min_high_ps": phase.PLATEAU,
        "min_low_ps": phase.PLATEAU,
        "min_period_ps": phase.MINIMUM,
        "u_ps": phase.UNCERTAINTY,
        "tolerance_ps": tolerance,
    }


def one(signal, points, rail, command, h, offset):
    shift = h * offset
    case = Trace(points, rail, h, shift)
    wanted = phase.bracket(signal, h, shift)
    try:
        # The loose window here isolates pulse admission from target agreement.
        result = trace.pair(case, settings(h, rail, 10000), command)
    except ValueError as exc:
        require(
            isinstance(wanted, str),
            f"CSV reader unexpectedly rejected {h} {shift} {exc}",
        )
        return False
    require(
        not isinstance(wanted, str)
        and (Q(result.lower_ps), Q(result.upper_ps)) == wanted,
        f"CSV interval disagrees {h} {shift} {result} {wanted}",
    )
    try:
        trace.pair(case, settings(h, rail, phase.TOLERANCE), command)
    except ValueError:
        observed = False
    else:
        observed = True
    require(
        observed == (phase.distance(wanted, command)[1] <= phase.TOLERANCE),
        "CSV command qualification disagrees",
    )
    return True


def cross_check(signal, points, rail, command):
    results = [
        one(signal, points, rail, command, Q(1000, rate), offset)
        for rate in phase.RATES
        for offset in OFFSETS
    ]
    return len(results), sum(results)
