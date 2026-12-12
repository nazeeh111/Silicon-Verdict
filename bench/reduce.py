"""Empirical boundary brackets and paired rail energy. No interpolation of failures."""

import csv
import math
from dataclasses import dataclass, field

from .archive import inputs, metadata, replay
from .model import LANES, POWER, require, loads, screened_lanes, digest


@dataclass
class Level:
    trials: int = 0
    lower: float = math.inf
    upper: float = -math.inf
    fails: dict = field(default_factory=dict)
    counts: dict = field(default_factory=dict)

    vectors_failed: dict = field(default_factory=dict)

    # Preserve replicate evidence independently for each lane AND vector.
    repeat_bounds: dict = field(default_factory=dict)

    def add(self, pulse, errors, vector=0):
        self.trials += 1
        self.lower = min(self.lower, pulse.lower_ps)
        self.upper = max(self.upper, pulse.upper_ps)
        for lane in LANES:
            band = self.repeat_bounds.setdefault(lane, {}).setdefault(vector, [-math.inf, math.inf])
            if lane in errors:
                band[0] = max(band[0], pulse.lower_ps)
            else:
                band[1] = min(band[1], pulse.upper_ps)
        for lane in errors:
            self.vectors_failed.setdefault(lane, set()).add(vector)
            self.fails[lane] = max(self.fails.get(lane, 0), pulse.lower_ps)
            self.counts[lane] = self.counts.get(lane, 0) + 1


def boundary(levels, lane, invalid):
    """Ordered levels from shortest to longest commanded period."""
    if invalid:
        return "invalid", None, None
    if any(a.upper >= b.lower for a, b in zip(levels, levels[1:])):
        return "unresolved", None, None
    if any(b.vectors_failed.get(lane, set()) - a.vectors_failed.get(lane, set())
           for a, b in zip(levels, levels[1:])):
        return "nonmonotonic", None, None
    bounds = {}
    for level in levels:
        for vector, (lo, hi) in level.repeat_bounds.get(lane, {}).items():
            old_lo, old_hi = bounds.get(vector, (-math.inf, math.inf))
            bounds[vector] = max(lo,old_lo), min(hi,old_hi)
            if bounds[vector][0] > bounds[vector][1]:
                return "nonmonotonic", None, None
    failed = [lane in level.fails for level in levels]
    if not any(failed):
        return "left_censored", None, levels[0].upper
    if all(failed):
        return "right_censored", levels[-1].fails[lane], None
    split = failed.index(False)
    return "bracketed", levels[split - 1].fails[lane], levels[split].upper


def summarize(root, frozen, energy=False):
    """Require a complete replay including post-controls and end seal before emitting."""
    plan, setup = inputs(root / "plan.json", root / "setup.json", frozen)
    meta = metadata(root, frozen)
    forecast = frozen.read_bytes()
    require(digest(forecast) == meta["prediction_sha256"], "changed forecast")
    blocked = screened_lanes(loads(forecast))
    levels = {t: Level() for t in plan["sweep_ps"]}
    invalid = 0
    guard_min = math.inf
    power = []
    previous = {}
    if energy:
        require(plan["energy_lanes"], "no energy experiment in this plan")
    for index, event, (pulse, errors, flags) in replay(root, frozen):
        kind, repeat, vector, period, lane = event
        if kind in POWER:
            if energy:
                previous[kind] = (index, pulse.rail_pj, bool(flags or errors))
                if len(previous) == 2:
                    active, quiet = previous["active"], previous["quiet"]
                    power.append((repeat, vector, lane, active, quiet))
                    previous = {}
        elif kind == "timing":
            levels[period].add(pulse, errors, vector)
            invalid += int(bool(flags))
        else:
            guard_min = min(guard_min, pulse.lower_ps)
            invalid += int(bool(flags or errors))
    require(meta == metadata(root, frozen), "run changed during replay")
    ordered = list(levels.values())
    if energy:
        spec = setup["calibration"]["energy"]
        rows = []
        for repeat, vector, lane, active, quiet in power:
            delta = active[1] - quiet[1]
            uncertainty = 2 * spec["u_pj"]
            status = "resolved" if delta > uncertainty else "below_resolution"
            if delta < -uncertainty:
                status = "negative"
            if invalid or active[2] or quiet[2]:
                status = "invalid"
            rows.append(dict(**meta, lane=lane, repeat=repeat, vector=vector, rail=spec["rail"],
                             active_index=active[0], quiet_index=quiet[0], status=status,
                             delta_pj=None if status == "invalid" else delta, u_pj=uncertainty))
        return rows
    rows = []
    for lane in LANES:
        status, lower, upper = boundary(ordered, lane, invalid)
        if not invalid and guard_min <= ordered[-1].upper:
            status, lower, upper = "unresolved", None, None
        if not invalid and lane in blocked:
            status, lower, upper = "control_censored", None, None
        rows.append(dict(**meta, lane=lane, status=status, fail_lower_ps=lower,
                         pass_upper_ps=upper, trials=sum(x.trials for x in ordered),
                         errors=sum(x.counts.get(lane, 0) for x in ordered),
                         invalid_trials=invalid))
    return rows


def write_csv(rows, stream):
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
