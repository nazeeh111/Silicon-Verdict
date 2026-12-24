"""Second reader of the printed SPICE values, using decimal arithmetic.

No imports from the floating-point reader or the solver adapter. The arithmetic
target, direction, source waveform, time scale and lane mapping are explicit.
A bracket describes two samples, not a bound on the underlying silicon delay.
"""

from decimal import ROUND_CEILING, ROUND_FLOOR, localcontext
from decimal import Decimal as D

from manufacturing.records import require

PINS = [29, 30, 31, 61, 62, 63]
VOLT = {"ff": D("1.32"), "tt": D("1.20"), "ss": D("1.08")}
STOP_FS = {"ff": 12000000, "tt": 15000000, "ss": 25000000}
STEP_FS = {"coarse": 4000, "fine": 2000, "one": 1000, "half": 500}
# Indexed by implementation, as separate from the physical order in plan.md.
PAIRS = {
    "carrytile": {31: (30, 63), 32: (31, 62)},
    "carryfliptile": {31: (61, 31), 32: (63, 30)},
}
ZERO, ONE = D(0), D(1)


def decimal_read(raw, corner, k, grid):
    with localcontext() as ctx:
        ctx.prec = 46
        return inspect(raw, corner, k, grid)


def inspect(raw, corner, k, grid):
    """Verify all seven voltages and retain marginal brackets in fs."""
    require(k in (31, 32), "unknown ripple length")
    v, end, step = VOLT[corner], STOP_FS[corner], STEP_FS[grid]
    half, margin = v / 2, v / 5
    # One with a falling carry-in gives a one in bit 31 only for k=31.
    left = [1, 0, 0, int(k == 31), 0, 0, int(k == 31)]
    right = [1 - level for level in left]
    events = [[] for _ in left]
    before, after, rows = 0, 0, 0
    prev = None
    for line in raw.splitlines():
        words = line.split()
        require(len(words) == 8, "voltage column count")
        t, *values = map(D, words)
        t *= 10**15
        require(t.is_finite() and all(x.is_finite() for x in values), "nonfinite")
        require(
            t == 0 if prev is None else 0 < t - prev[0] <= step + 1,
            "sample spacing",
        )
        expect = v * min(ONE, max(ZERO, (1025000 - t) / 50000))
        require(abs(values[0] - expect) < D("0.0000001"), "branch ramp changed")
        if t <= 500000 or t >= end - 500000:
            pattern = left if t <= 500000 else right
            before += t <= 500000
            after += t >= end - 500000
            require(
                all(
                    abs(x - v * level) <= margin
                    for x, level in zip(values, pattern, strict=True)
                ),
                "pre or post state",
            )
        if prev is not None:
            prior, old = prev
            for i, (a, b) in enumerate(zip(old, values, strict=True)):
                if a == half:
                    require(
                        b != half and events[i] and (b > half) == events[i][-1][1],
                        "flat or tangential threshold",
                    )
                elif (a < half and b >= half) or (a > half and b <= half):
                    # Centroid of sample times weighted by the opposite
                    # sample's absolute distance from the threshold.
                    fraction = (abs(b - half) * prior + abs(a - half) * t) / abs(a - b)
                    events[i].append(
                        (
                            fraction,
                            int(b > a),
                            int(prior.to_integral_value(rounding=ROUND_FLOOR)),
                            int(t.to_integral_value(rounding=ROUND_CEILING)),
                        )
                    )
        prev = t, values
        rows += 1
    require(
        rows >= end // step and min(before, after) > 10 and abs(prev[0] - end) < 1,
        "incomplete waveform",
    )
    require(
        all(len(group) % 2 == 1 for group in events)
        and len(events[0]) == 1
        and all(
            event[1] == (right[i] ^ (j % 2))
            for i, group in enumerate(events)
            for j, event in enumerate(group)
        ),
        "direction sequence",
    )
    launch = events[0][0][0]
    require(abs(launch - 1000000) < 1, "wrong source midpoint")
    result = {"trigger_fs": round(launch), "rows": rows, "endpoints": {}}
    brackets = {}
    for bit, edges in zip(PINS, events[1:], strict=True):
        require(edges[0][0] > launch, "premature output")
        result["endpoints"][str(bit)] = {
            "directions": [x[1] for x in edges],
            "crossings_fs": [round(x[0]) for x in edges],
            "last_delay_fs": round(edges[-1][0] - launch),
            "monotone_threshold": len(edges) == 1,
        }
        brackets[str(bit)] = [list(edge[2:]) for edge in edges]
    return result, brackets


def paired_read(mode, corner, timing):
    """Independently evaluate the predeclared two-grid rule and selection."""
    rows = []
    for ones, (direct, neural) in PAIRS[mode].items():
        lanes = {}
        for bit in map(str, PINS):
            shifts, single = {}, True
            for grid in ("coarse", "fine"):
                pair = [
                    timing[ones, policy, grid]["endpoints"][bit]
                    for policy in ("original", "coupled")
                ]
                single &= all(len(t["directions"]) == 1 for t in pair)
                shifts[grid] = pair[1]["last_delay_fs"] - pair[0]["last_delay_fs"]
            amount = abs(shifts["fine"])
            change = abs(shifts["fine"] - shifts["coarse"])
            radius = 5 + 2 * change
            classification = "unresolved"
            if not single:
                classification = "multiple_crossings"
            elif amount + radius < 5000:
                classification = "within_band"
            elif amount >= 5000 + radius:
                classification = "outside_band"
            lanes[bit] = {
                "delta_fs": shifts,
                "paired_grid_change_fs": change,
                "sensitivity_fs": amount + radius,
                "classification": classification,
            }
        contrasts = {}
        for grid in ("coarse", "fine"):
            summary = {}
            for policy in ("original", "coupled"):
                data = timing[ones, policy, grid]["endpoints"]
                summary[policy + "_fs"] = (
                    data[str(direct)]["last_delay_fs"]
                    - data[str(neural)]["last_delay_fs"]
                )
            summary["change_fs"] = (
                lanes[str(direct)]["delta_fs"][grid]
                - lanes[str(neural)]["delta_fs"][grid]
            )
            contrasts[grid] = summary
        rows.append(
            {
                "ones": ones,
                "selected": {"default": direct, "neural": neural},
                "direct_minus_neural": contrasts,
                "lanes": lanes,
            }
        )
    return {"mode": mode, "corner": corner, "rows": rows}
