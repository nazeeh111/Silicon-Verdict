"""Reduce voltage traces without converting a propagation result into a clock period."""

from itertools import pairwise

from manufacturing.records import require

from .. import simulator as sim
from .circuit import BITS, PERIOD, SOLVERS, TARGETS, VARIANTS, operands


def columns():
    return ["branch", *(f"d{k}" for k in BITS)]


def sign(k, bit):
    a, q = operands(k, "original")
    start = ((a + q + 1) >> (bit % 32)) & 1
    end = ((a + q) >> (bit % 32)) & 1
    require(start != end, "expected a transitioning bit")
    return start, end


def edges(data, col, volts):
    events = []
    for rising in (False, True):
        for t in sim.crossing(data, col, volts / 2, rising):
            events.append((t, int(rising)))
    return sorted(events)


def plateau(data, col, target, volts, limit):
    """Validate 500 ps at each end, including any short excursions in the saved trace."""
    before, after = target
    groups = (
        [r[col] / volts for r in data if r[0] * 1e12 <= 500],
        [r[col] / volts for r in data if r[0] * 1e12 >= limit - 500],
    )
    for view, logic in zip(groups, (before, after), strict=True):
        require(
            len(view) > 10 and all(abs(x - logic) <= 0.2 for x in view),
            "initial or final plateau",
        )


def reduce_trace(data, corner, k, quality):
    import math

    voltage = float(sim.VIEWS[corner][0])
    limit = PERIOD[corner]
    step = (
        SOLVERS[quality][1] if quality in SOLVERS else {"one": 1, "half": 0.5}[quality]
    )
    require(
        len(data) >= limit // step
        and 0 <= data[0][0] * 1e12 <= step
        and abs(data[-1][0] * 1e12 - limit) < 1e-3,
        "incomplete time span",
    )
    require(
        all(len(r) == 8 and all(math.isfinite(x) for x in r) for r in data)
        and all(0 < (b[0] - a[0]) * 1e12 <= step + 1e-3 for a, b in pairwise(data)),
        "invalid columns or time grid",
    )
    plateau(data, 1, (1, 0), voltage, limit)
    launch = edges(data, 1, voltage)
    require(
        len(launch) == 1 and launch[0][1] == 0 and abs(launch[0][0] - 1000) < 1e-3,
        "wrong ideal branch pulse",
    )
    origin = launch[0][0]
    endpoints = {}
    for j, bit in enumerate(BITS, start=2):
        expected = sign(k, bit)
        plateau(data, j, expected, voltage, limit)
        samples = edges(data, j, voltage)
        require(
            samples
            and samples[0][0] > origin
            and all(
                s[1] == (expected[1] if i % 2 == 0 else expected[0])
                for i, s in enumerate(samples)
            )
            and samples[-1][1] == expected[1],
            "missing or wrong transition",
        )
        endpoints[str(bit)] = {
            "directions": [z for _, z in samples],
            "crossings_fs": [round(t * 1000) for t, _ in samples],
            "last_delay_fs": round((samples[-1][0] - origin) * 1000),
            "monotone_threshold": len(samples) == 1,
        }
    return {
        "trigger_fs": round(origin * 1000),
        "rows": len(data),
        "endpoints": endpoints,
    }


def compare(mode, corner, views):
    """Report paired sensitivity at fixed lane, input class and model."""
    rows = []
    for k, chosen in TARGETS[mode].items():
        delays = {}
        for bit in BITS:
            deltas = {}
            single = True
            for grid in SOLVERS:
                original, new = [
                    views[(k, variant, grid)]["endpoints"][str(bit)]
                    for variant in VARIANTS
                ]
                single &= original["monotone_threshold"] and new["monotone_threshold"]
                deltas[grid] = new["last_delay_fs"] - original["last_delay_fs"]
            value = deltas["fine"]
            drift = abs(deltas["coarse"] - value)
            # One femtosecond allowance for the difference of rounded delays
            # and two for the difference of differences.
            expanded = abs(value) + 1 + 2 * (drift + 2)
            if not single:
                disposition = "multiple_crossings"
            elif expanded < 5000:
                disposition = "within_band"
            elif abs(value) - 1 - 2 * (drift + 2) >= 5000:
                disposition = "outside_band"
            else:
                disposition = "unresolved"
            delays[str(bit)] = {
                "delta_fs": deltas,
                "paired_grid_change_fs": drift,
                "sensitivity_fs": expanded,
                "classification": disposition,
            }
        names = ("default", "neural") if mode == "carrytile" else ("neural", "default")
        sel = dict(zip(names, chosen, strict=True))
        contrasts = {}
        for grid in SOLVERS:
            both = []
            for variant in VARIANTS:
                points = views[(k, variant, grid)]["endpoints"]
                gap = (
                    points[str(sel["default"])]["last_delay_fs"]
                    - points[str(sel["neural"])]["last_delay_fs"]
                )
                both.append(gap)
            contrasts[grid] = {
                "original_fs": both[0],
                "coupled_fs": both[1],
                "change_fs": both[1] - both[0],
            }
        rows.append(
            {
                "ones": k,
                "selected": sel,
                "direct_minus_neural": contrasts,
                "lanes": delays,
            }
        )
    return {"mode": mode, "corner": corner, "rows": rows}
