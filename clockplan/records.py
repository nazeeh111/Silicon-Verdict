"""Read forecasts, keep their units exact and construct the observable experiment."""

import csv
import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from io import StringIO


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fs(value):
    """Read a decimal picosecond value without passing through a float."""
    require(
        isinstance(value, str)
        and re.fullmatch(r"-?[0-9]{1,18}(?:\.[0-9]{1,3})?", value),
        f"expected ps with at most three decimals, got {value!r}",
    )
    whole, _, part = value.removeprefix("-").partition(".")
    return (int(whole) * 1000 + int(part.ljust(3, "0"))) * (
        -1 if value.startswith("-") else 1
    )


def ps(value):
    whole, frac = divmod(abs(value), 1000)
    return ("-" if value < 0 else "") + f"{whole}.{frac:03}".rstrip("0").rstrip(".")


def number(value):
    if re.fullmatch(r"0x[a-fA-F0-9]{1,1024}", value):
        return int(value, 16)
    require(
        re.fullmatch("[0-9]{1,1234}", value),
        f"expected unsigned decimal or hex, got {value!r}",
    )
    return int(value)


def name(value):
    require(
        re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_./:+@=-]{0,255}", value),
        f"invalid identifier {value!r}",
    )
    return value


@dataclass(frozen=True)
class Grid:
    first: int = 1000
    last: int = 10**15
    step: int = 1000
    menu: tuple = ()

    def __post_init__(self):
        require(
            all(
                type(t) is int and t > 0
                for t in (self.first, self.last, self.step, *self.menu)
            ),
            "use positive integer femtoseconds",
        )
        require(self.last >= self.first, "empty clock range")
        if self.menu:
            require(
                tuple(sorted(set(self.menu))) == self.menu
                and (self.first, self.last, self.step)
                == (self.menu[0], self.menu[-1], 1),
                "ambiguous clock menu",
            )

    @classmethod
    def explicit(cls, values):
        entries = tuple(sorted(values))
        require(entries, "empty clock menu")
        return cls(entries[0], entries[-1], 1, entries)

    def clip(self, lo, hi):
        """Inclusive fs bounds to the first and last actual settings, even on a sparse menu."""
        if self.menu:
            i, j = bisect_left(self.menu, lo), bisect_right(self.menu, hi)
            return (self.menu[i], self.menu[j - 1]) if i < j else None
        left = self.first + max(0, -((self.first - lo) // self.step)) * self.step
        right = (
            self.first + ((min(hi, self.last) - self.first) // self.step) * self.step
        )
        return (left, right) if left <= right else None


@dataclass(frozen=True)
class Protocol:
    grid: Grid
    model: int = 25000
    delivery: int = 25000
    common: bool = False
    reversal: bool = False
    setup_only: bool = False
    keep: tuple = ()
    rate: int | None = None
    guard: int = 0
    goal: str | None = None

    def __post_init__(self):
        require(
            all(type(t) is int and t >= 0 for t in (self.model, self.delivery)),
            "uncertainty must be nonnegative",
        )
        require(
            all(type(b) is bool for b in (self.common, self.reversal, self.setup_only)),
            "invalid flags",
        )
        if self.goal is not None:
            require(
                isinstance(self.goal, str)
                and re.fullmatch(
                    r"[0-9]{1,128}(?:/[1-9][0-9]{0,127}|\.[0-9]{1,128})?", self.goal
                )
                and 0 < Fraction(self.goal) <= 1,
                "goal must be a fraction in (0,1], for example 1/128",
            )
        require(
            type(self.guard) is int
            and self.guard >= 0
            and (
                (self.rate is None and not self.guard)
                or type(self.rate) is int
                and self.rate > 0
            ),
            "use an integer rate above zero and a nonnegative reader allowance",
        )
        require(
            isinstance(self.grid, Grid)
            and type(self.keep) is tuple
            and all(
                type(t) is int and self.grid.clip(t, t) == (t, t) for t in self.keep
            )
            and self.keep == tuple(sorted(set(self.keep))),
            "retained settings must be distinct and on the clock menu",
        )


@dataclass(frozen=True)
class Lane:
    lane: str
    method: str
    setup: int
    hold: int | None
    bit: int | None
    held: int | None
    before: int | None
    after: int | None


REQUIRED = (
    "case",
    "run",
    "lane",
    "method",
    "setup_ps",
    "bit",
    "held",
    "before",
    "after",
)
OPTIONAL = ("stimulus", "weight", "hold_ps", "clock")
FIELDS = REQUIRED + OPTIONAL
DATA = ("bit", "held", "before", "after")


@dataclass(frozen=True)
class Trial:
    id: str
    stimulus: str
    weight: int
    runs: tuple


@dataclass(frozen=True)
class Run:
    label: str
    clock: str
    lanes: tuple


def parse(data):
    reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = next(reader, [])
    missing = sorted(set(REQUIRED) - set(header))
    unknown = sorted(set(header) - set(FIELDS))
    require(
        not missing and not unknown and len(set(header)) == len(header),
        f"check CSV header and duplicates. Missing {missing}, unexpected {unknown}",
    )
    groups = defaultdict(lambda: defaultdict(dict))
    attributes = {}
    links = {}
    for values in reader:
        try:
            require(len(values) == len(header), "wrong field count")
            row = dict(zip(header, values, strict=True))
            tag, run, lane, method = (name(row[k]) for k in REQUIRED[:4])
            meta = (name(row.get("stimulus", tag)), number(row.get("weight", "1")))
            require(
                meta[1] > 0 and attributes.setdefault(tag, meta) == meta,
                "inconsistent stimulus or weight",
            )
            clock = name(row.get("clock", run))
            require(
                links.setdefault(run, clock) == clock, "inconsistent clock grouping"
            )
            require("/" not in run, "run names cannot include the lane separator /")
            slots = groups[tag][run]
            require(lane not in slots, f"repeated lane {tag}/{run}/{lane}")
            setup = fs(row["setup_ps"])
            require(setup > 0, "nonpositive setup requirement")
            hold = fs(row["hold_ps"]) if row.get("hold_ps") else None
            if method == "control":
                require(
                    not any(row[k] for k in DATA),
                    "leave bit and words blank on control rows",
                )
                bits = (None,) * 4
            else:
                bits = tuple(number(row[k]) for k in DATA)
                require(bits[0] < 4096, "output bit out of range")
            slots[lane] = Lane(lane, method, setup, hold, *bits)
        except ValueError as exc:
            raise ValueError(f"CSV line {reader.line_num} — {exc}") from exc
    require(groups, "no cases")
    # Infer the roster from the union so a missing copy in the first case fails too.
    roster = defaultdict(set)
    for runs in groups.values():
        for label, slots in runs.items():
            roster[label].update((k, a.method) for k, a in slots.items())
    for label, template in roster.items():
        methods = {x for _, x in template}
        require(
            "control" in methods and len(methods) == 3,
            f"{label} requires two method names and at least one control",
        )
    panel = []
    for tag, runs in sorted(groups.items()):
        require(
            runs.keys() == roster.keys(),
            f"{tag} missing run {sorted(roster.keys() - runs.keys())}",
        )
        plan = []
        arithmetic = set()
        for label, slots in sorted(runs.items()):
            require(
                {(k, a.method) for k, a in slots.items()} == roster[label],
                f"{tag}/{label} missing or changed lane or method",
            )
            words = {
                (a.before, a.after) for a in slots.values() if a.method != "control"
            }
            require(
                len(words) == 1,
                f"{tag}/{label} inconsistent expected result across implementations",
            )
            arithmetic.update(words)
            plan.append(
                Run(label, links[label], tuple(slots[k] for k in sorted(slots)))
            )
        require(
            len(arithmetic) == 1, f"{tag} inconsistent expected transition across runs"
        )
        panel.append(Trial(tag, *attributes[tag], tuple(plan)))
    return tuple(panel)


@dataclass(frozen=True)
class Bound:
    clock: str
    low: int
    high: int
    passes: str
    misses: str


@dataclass(frozen=True)
class Candidate:
    trial: Trial
    winners: tuple
    bounds: tuple
    problems: tuple


def first_accepted(threshold, protocol):
    """First integer separation whose lower bracket reaches an inclusive bound."""
    rate = protocol.rate
    if rate is None:
        return threshold
    # h=10**6/rate fs. L(y)=(ceil(y/h)-2)h-guard must be >= threshold.
    index = -(-((threshold + protocol.guard) * rate) // 1_000_000) + 1
    return index * 1_000_000 // rate + 1


def last_accepted(threshold, protocol):
    """Last integer separation whose upper bracket is strictly below the bound."""
    rate = protocol.rate
    if rate is None:
        return threshold - 1
    # U(y)=(floor(y/h)+2)h+guard must be < threshold.
    first_bad = -(-((threshold - protocol.guard) * rate) // 1_000_000) - 2
    return -(-(first_bad * 1_000_000) // rate) - 1


def predict(trial, protocol):
    """Nominate the direction from all copies. A mixed order cannot earn a win."""
    problems = []
    winners = []
    methods = set()
    clocks = defaultdict(list)
    for run in trial.runs:
        lanes = defaultdict(list)
        for a in run.lanes:
            where = f"{run.label}/{a.lane}"
            if a.hold is None and not protocol.setup_only:
                problems.append((where, "hold unknown"))
            if a.hold is not None and a.hold < 0:
                problems.append((where, "negative hold slack"))
            if a.method != "control":
                if not (a.after ^ a.before) >> a.bit & 1:
                    problems.append((where, "no transition"))
                if not (a.after ^ a.held) >> a.bit & 1:
                    problems.append((where, "hidden missed write"))
            lanes[a.method].append((a.setup, where))
        monitors = lanes.pop("control")
        x, y = sorted(lanes, key=lambda label: (max(lanes[label])[0], label))
        methods.add(tuple(sorted((x, y))))
        if max(lanes[x])[0] >= min(lanes[y])[0]:
            problems.append((run.label, "tied or interleaved copies"))
            winners.append(None)
            continue
        winners.append(x)
        key = "common" if protocol.common else run.clock
        clocks[key].append((max(lanes[x] + monitors), min(lanes[y])))
    if protocol.reversal:
        require(
            len(trial.runs) == 2 and len(methods) == 1,
            "reversal needs the same methods on exactly two runs",
        )
        if None not in winners and winners[0] == winners[1]:
            problems.append((trial.id, "no ranking reversal"))
    bounds = []
    for key, rows in sorted(clocks.items()):
        low, accepts = max(pair[0] for pair in rows)
        high, rejects = min(pair[1] for pair in rows)
        # The late side is strict. Convert to a closed integer interval only once.
        bounds.append(
            Bound(
                key,
                first_accepted(low + protocol.model, protocol),
                last_accepted(high - protocol.model, protocol),
                accepts,
                rejects,
            )
        )
    return Candidate(trial, tuple(winners), tuple(bounds), tuple(problems))


def windows(candidate, grid, jitter):
    if candidate.problems:
        return None
    result = tuple(grid.clip(b.low + jitter, b.high - jitter) for b in candidate.bounds)
    return result if None not in result else None
