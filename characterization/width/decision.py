"""Predeclared width-control rules. The 5 ns guards never bracket a lane."""

from itertools import pairwise

from characterization.words import evaluate
from manufacturing.records import require

from . import inputs as i

LANES = ("10", "11", "12", "13")
BINARY = ("10", "13")
SKEW = ("11", "12")
PRIMARY = (1670, 1700, 1730)
HANDOFF = ("fixed", "half")


def read(row):
    """A stable single-lane contradiction survives an ambiguous neighbor."""
    readings = row["measurements"]
    require(set(readings) == set(i.MODES), "wrong solver settings")
    allow = {"target_shift", "probe_indeterminate", "refined_indeterminate"}
    global_error = bool(set(row["flags"]) - allow)
    lanes = {}
    for lane in LANES:
        counts = [v for m in i.MODES for v in readings[m]["reads"][lane]]
        require(
            len(counts) == 4
            and all(x is None or type(x) is int and 0 <= x < 256 for x in counts),
            "malformed reads",
        )
        lanes[lane] = counts[0] if not global_error and len(set(counts)) == 1 else None
    if not row["flags"]:
        require(
            row["score"]
            and None not in lanes.values()
            and row["score"]["bytes"] == lanes,
            "invalid qualification",
        )
    else:
        require(row["score"] is None, "qualified missing case")
    return lanes


def direction(pair, values):
    bits = [values[str(k)] for k in pair]
    return None if None in bits else evaluate.verdict([v == 28 for v in bits])


def assess(grid, guards, controls):
    """grid contains one dict per arm with periods keyed by integer ps."""
    require(
        set(grid) == set(guards) == set(HANDOFF)
        and all(type(v) is bool for v in (*guards.values(), controls)),
        "controls",
    )
    for tests in grid.values():
        require(set(tests) == set(i.TIMES), "period inventory")
    require(grid["fixed"][1700] == grid["half"][1700], "mismatched common stimulus")
    violations = []
    missing = []
    false_lanes = []
    series = {}
    no_bracket = []
    faults = []
    periods = {}
    shape = []
    passbits = {}
    for policy in HANDOFF:
        trials = grid[policy]
        periods[policy] = {}
        for p in i.TIMES:
            row = trials[p]
            if row is None or row["flags"]:
                missing.append([policy, p, ["absent"] if row is None else row["flags"]])
            values = {k: None for k in LANES} if row is None else read(row)
            pairs = [direction(pair, values) for pair in evaluate.NEIGHBORS]
            periods[policy][str(p)] = {"bytes": values, "neighbors": pairs}
            if p not in PRIMARY or p == 1700 and policy == "half":
                continue
            name = "shared" if p == 1700 else policy
            for lane, byte in values.items():
                target = lane in BINARY
                if byte is not None and (byte == 28) != target:
                    false_lanes.append([name, p, lane, byte])
                if byte is not None and byte % 4:
                    faults.append([name, p, lane, byte])
        boundaries = {}
        for lane in LANES:
            observed = [(p, periods[policy][str(p)]["bytes"][lane]) for p in i.TIMES]
            known = [(p, v == 28) for p, v in observed if v is not None]
            changes = [[a, b] for (a, x), (b, y) in pairwise(known) if x and not y]
            if changes:
                violations.append([policy, lane, changes])
            bounded = {flag for _, flag in known} == {False, True}
            if len(known) == len(i.TIMES) and not bounded:
                no_bracket.append(
                    [policy, lane, "all_pass" if known[0][1] else "all_fail"]
                )
            bounds = None
            if len(known) == len(i.TIMES) and bounded and not changes:
                bounds = [
                    max(p for p, v in known if not v),
                    min(p for p, v in known if v),
                ]
            boundaries[lane] = bounds
        series[policy] = boundaries
        passbits[policy] = []
        for left, right in evaluate.NEIGHBORS:
            a, b = [boundaries[str(z)] for z in (left, right)]
            passbits[policy].append(
                None if not a or not b else [b[0] - a[1], b[1] - a[0]]
            )
    shifts = []
    for p in i.TIMES:
        if p == 1700 or any(
            (policy, p) in {(w, v) for w, v, _ in missing} for policy in HANDOFF
        ):
            continue
        u, v = [periods[k][str(p)]["bytes"] for k in HANDOFF]
        if u != v:
            shape.append([p, [k for k in LANES if u[k] != v[k]]])
        for m in i.MODES:
            x, y = [grid[k][p]["measurements"][m]["pin"]["period_fs"] for k in HANDOFF]
            shifts.append([p, m, x - y])
    complete = not missing and controls and all(guards.values())
    interior = None
    residual = None
    bounds = None
    if complete and not violations and not no_bracket:
        upper = max(series[w][b][1] for w in HANDOFF for b in BINARY)
        lower = min(series[w][s][0] for w in HANDOFF for s in SKEW)
        residual = lower - upper - 50
        bounds = [upper, lower]
        if residual > 0:
            interior = [upper + 25, lower - 25]
    discrete = (
        "contradicted"
        if false_lanes or faults
        else ("missing" if any(p in PRIMARY for _, p, _ in missing) else "matched")
    )
    decision = "withheld"
    if complete:
        decision = (
            "supported"
            if (discrete == "matched" and interior and interior[0] < 1700 < interior[1])
            else "not_supported"
        )
    return {
        "complete": complete,
        "primary": decision,
        "sampled": discrete,
        "missing": missing,
        "prior": controls,
        "guards": guards,
        "word_counterexamples": false_lanes,
        "low_bit_counterexamples": faults,
        "lane_reversals": violations,
        "unbracketed": no_bracket,
        "observations": periods,
        "lane_brackets_ps": series,
        "pair_intervals_ps": passbits,
        "binary_upper_skew_lower_ps": bounds,
        "residual_ps": residual,
        "word_only_open_ps": interior,
        "different_bytes": shape,
        "fixed_minus_half_pin_fs": shifts,
        "max_abs_pin_change_fs": max((abs(x[2]) for x in shifts), default=None),
    }
