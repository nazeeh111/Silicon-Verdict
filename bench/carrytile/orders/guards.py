"""Can the control pass at the same request as an arithmetic split?

Keep the sampled taps separate from the other registers. These are model
comparisons. Passing setup here is never permission to operate hardware.
"""

from itertools import product
from typing import NamedTuple

from manufacturing.records import require

from . import positions, solver

STATIC = 25_000
JITTER = 25_000
TOTAL = STATIC + JITTER
LEVELS = ("arithmetic", "control", "targets", "word", "taps")


class Limits(NamedTuple):
    fast: int
    slow: int
    control: int
    targets: tuple[int, int]
    peaks: tuple[int, int]
    taps: tuple[int, ...]

    def lower(self, level):
        return max(self.requirements(level))

    def requirements(self, level):
        require(level in LEVELS, "unknown control test")
        groups = ((self.fast,), (self.control,), self.targets, self.peaks, self.taps)
        return tuple(p for group in groups[: LEVELS.index(level) + 1] for p in group)

    def window(self, level):
        # Never sort the new lower end with the slow end. An impossible
        # control becomes an empty interval, not a new comparison.
        return (self.lower(level) + TOTAL + 999) // 1000, (
            self.slow - TOTAL - 1
        ) // 1000

    def passes(self, t, level):
        return (
            all(t * 1000 - JITTER >= p + STATIC for p in self.requirements(level))
            and t * 1000 + JITTER < self.slow - STATIC
        )

    def snapshot(self, t):
        # The largest and smallest possible counts under the assumed
        # threshold model. No capture value is inferred for an ambiguous tap.
        least = sum(t * 1000 - TOTAL >= p for p in self.taps)
        most = sum(t * 1000 + TOTAL >= p for p in self.taps)
        return {
            "request_ps": t,
            "taps_min": least,
            "taps_max": most,
            "control_margin_fs": t * 1000 - TOTAL - self.control,
            "target_margins_fs": [t * 1000 - TOTAL - p for p in self.targets],
            "lane_margins_fs": [t * 1000 - TOTAL - p for p in self.peaks],
            "fast_margin_fs": t * 1000 - TOTAL - self.fast,
            "slow_margin_fs": self.slow - TOTAL - 1 - t * 1000,
        }


class Test(NamedTuple):
    pair: tuple[Limits, Limits]
    mass: int
    case: dict


def command(case, arm):
    """Always match the bypass timing view, even when arithmetic decodes."""
    from asic.carrytile.encoded.visibility import Trial

    cfg = arm["setting"]
    require(0 <= cfg < 64 and cfg & 3 == 3, "arithmetic configuration")
    before = case["a"] + case["q"] + case["c"]
    after = case["a"] + case["q"] + 1 - case["c"]
    width = int(arm["mode"].split("-f")[1])
    trial = Trial(
        case["a"],
        case["q"],
        case["c"],
        tuple(arm["targets"]),
        tuple(arm["registers"]),
        cfg | 12,
    )
    for j, (r, b) in enumerate(zip(trial.loaded, trial.indices, strict=True)):
        old = (before >> b) & 1
        decode = 0 if cfg & (4 << j) else (1 << width) - 1
        require(
            0 <= b < 32
            and (r ^ decode) == trial.q
            and (r >> b) & 1 == old
            and ((after >> b) & 1) == 1 - old
            and old == (trial.carry ^ ((cfg >> (4 + j)) & 1)),
            "bypass transition or decode",
        )
    for held in (False, True):
        steps, data = trial.transaction("bypass_held" if held else "bypass")
        value = cfg | (0xCC if held else 0x8C)
        require(
            steps[16:18] == [0x3C000 | value] * 2 and data[21] == data[75] == value,
            "command mismatch",
        )
        for j, b in enumerate(trial.indices):
            expected = ((before if held else after) >> b) & 1
            require(
                data[4 * j : 4 * j + 4] == trial.loaded[j].to_bytes(4, "little")
                and data[54 + 4 * j : 58 + 4 * j] == bytes([255 * expected]) * 4,
                "bypass register or selected bit",
            )
    return trial


def prepare(case, arm, corner, data):
    trial = command(case, arm)
    mask = (trial.control >> 4) & 3
    key = arm["mode"] + "-" + corner
    by_bit = data[0][key][mask * 2 + trial.carry]
    view = data[1][key]
    sign = ("rise", "fall")[trial.carry]
    fast, slow = sorted(arm["periods_fs"])
    return Limits(
        fast,
        slow,
        view["unrestricted"]["control_fs"],
        tuple(by_bit[32 * i + b] for i, b in enumerate(trial.indices)),
        tuple(view["bypass"][mask][sign]["peak_fs"]),
        tuple(view["taps_fs"][sign]),
    )


def population(cases, examples, corner, data):
    result = []
    for (raw, weight), case in zip(cases, examples, strict=True):
        pair = tuple(prepare(case, a, corner, data) for a in case["orders"])
        require(
            len(pair) == 2
            and weight > 0
            and all(
                (d.fast, d.slow) == tuple(sorted(p))
                for d, p in zip(pair, raw, strict=True)
            ),
            "missing order",
        )
        result.append(Test(pair, weight, case))
    return result


def oracle(group, level, same):
    """Enumerate thresholds using raw inequalities and no window conversion.

    At the smallest optimal x or y, stepping back one tick loses a passing
    condition. Try each possible first passing tick and intersect hit sets.
    """
    coords = [set(), set()]
    for item in group:
        for j, arm in enumerate(item.pair):
            for p in arm.requirements(level):
                q, rem = divmod(p + STATIC + JITTER, 1000)
                coords[j].add(q + bool(rem))
    if same:
        both = coords[0] | coords[1]
        coords = [both, both]
    rows = []
    for j, tests in enumerate(coords):
        # Mask dominance is not assumed. Deduplicate only exactly equal hit sets.
        first = {}
        for t in sorted(tests):
            hits = frozenset(
                i for i, x in enumerate(group) if x.pair[j].passes(t, level)
            )
            if hits:
                first.setdefault(t if same else hits, (t, hits))
        rows.append(first)
    best = 0
    choice = ()
    options = (
        ((rows[0][t], rows[1][t]) for t in rows[0] if t in rows[1])
        if same
        else product(rows[0].values(), rows[1].values())
    )
    for (x, a), (y, b) in options:
        mass = sum(group[i].mass for i in a & b)
        if mass > best:
            best, choice = mass, (x, y)
    return best, choice


def hits(group, level, points):
    if not points:
        return []
    return [
        i
        for i, test in enumerate(group)
        if all(a.passes(t, level) for a, t in zip(test.pair, points, strict=True))
    ]


def solve(group, level, same):
    boxes = [(tuple(z.window(level) for z in x.pair), x.mass) for x in group]
    mass, ticks = solver.sweep(boxes, same)
    require((mass, ticks) == oracle(group, level, same), "different control optimum")
    ids = hits(group, level, ticks)
    require(mass == sum(group[i].mass for i in ids), "recount")
    return mass, ticks, ids


def restrict(group, floor):
    return [x for x in group if positions.minimum(x.case) >= floor]
