"""Plan for losing every calibrated preset in one unknown closed band.

Offline only. Integer femtoseconds throughout. A case needs a hit in every
required interval. Choose settings before the loss. Reuse surviving hits,
without recalibration or inventing observations.
"""

import argparse
import csv
import hashlib
import io
import json
import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

LABELS = ("ordinary", "survivors", "fixed")
HOLD = {"physical": False, "measurements": 0, "approved": False, "decision": "HOLD"}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def integer(v, lower=0):
    check(type(v) is int and v >= lower, f"need integer >= {lower}")
    return v


def fs(text):
    check(
        isinstance(text, str) and re.fullmatch(r"[0-9]{1,21}(\.[0-9]{1,3})?", text),
        f"expected unsigned ps with up to 3 decimal places, got {text!r}",
    )
    a, _, b = text.partition(".")
    return int(a) * 1000 + int(b.ljust(3, "0"))


def ps(t):
    a, b = divmod(t, 1000)
    return f"{a}.{b:03}".rstrip("0").rstrip(".")


@dataclass(frozen=True)
class Menu:
    first: int
    last: int
    step: int
    values: tuple = ()

    def __post_init__(self):
        for p in (self.first, self.last, self.step, *self.values):
            integer(p, 1)
        check(self.last >= self.first, "empty range")
        if self.values:
            check(
                tuple(sorted(set(self.values))) == self.values
                and (self.first, self.last, self.step)
                == (self.values[0], self.values[-1], 1),
                "ambiguous menu",
            )

    def first_in(self, a, b):
        if self.values:
            i = bisect_left(self.values, a)
            if i == len(self.values):
                return None
            x = self.values[i]
        else:
            x = self.first + max(0, -((self.first - a) // self.step)) * self.step
        return x if x <= min(self.last, b) else None

    def contains(self, t):
        return self.first_in(t, t) == t


def validate(jobs, menu, budget, band, keep):
    integer(budget)
    check(budget <= 128, "use at most 128 settings for this exact search")
    integer(band)
    check(
        tuple(sorted(set(keep))) == keep and len(keep) <= budget,
        "check retained settings and budget",
    )
    for p in keep:
        check(menu.contains(integer(p, 1)), "retained setting unavailable")
    for intervals, weight in jobs.values():
        integer(weight, 1)
        check(intervals, "case without clock groups")
        for a, b in intervals:
            check(
                integer(a, 1) <= integer(b, 1)
                and menu.contains(a)
                and menu.contains(b),
                "invalid interval or endpoint outside menu",
            )


def encode(jobs, menu, keep):
    """Group identical cases. Lay out one bit per case in each obligation column."""
    grouped = Counter()
    for intervals, weight in jobs.values():
        grouped[tuple(sorted(set(intervals)))] += weight
    n = len(grouped)
    width = max(map(len, grouped), default=0)
    events = Counter()
    weights = tuple(grouped.values())
    for i, row in enumerate(grouped):
        for j in range(width):
            left, right = row[min(j, len(row) - 1)]
            bit = 1 << (n * j + i)
            events[left] ^= bit
            events[right + 1] ^= bit
    for x in keep:
        events[x] ^= 0
        events[x + 1] ^= 0
    boundaries = sorted(events)
    atoms = []
    active = 0
    for a, b in pairwise(boundaries):
        active ^= events[a]
        lo = menu.first_in(a, b - 1)
        if lo is not None and (active or lo in keep):
            atoms.append((lo, b - 1, active))

    @lru_cache(maxsize=8192)
    def value(hits):
        complete = hits & ((1 << n) - 1)
        for _ in range(1, width):
            hits >>= n
            complete &= hits
            if not complete:
                return 0
        score = 0
        while complete:
            x = complete & -complete
            score += weights[x.bit_length() - 1]
            complete -= x
        return score

    return atoms, value


def search(jobs, menu, budget, band, keep=(), limit=4000000):
    """Enumerate leftmost witnesses for every relevant membership and separation.

    For the next request in a constant-membership cell, use the first legal
    preset there, plus the first preset strictly past each earlier request's
    loss band in that cell. Retained presets sit in their own singleton cells.
    """
    validate(jobs, menu, budget, band, keep)
    integer(limit)
    atoms, value = encode(jobs, menu, keep)
    ends = [b for _, b, _ in atoms]
    best = [{} for _ in range(budget + 1)]
    examined = 0
    prefixes = [0]
    pts = []

    def record():
        # For each anchor drop the longest block starting there. The complement
        # is a prefix plus a suffix. Intersect surviving hits for the fixed set.
        nonlocal examined
        examined += 1
        if limit and examined > limit:
            raise ValueError(
                "search limit reached, no optimum issued. Narrow the menu, lower the budget or increase --limit"
            )
        n = len(pts)
        union = prefixes[-1]
        total = value(union)
        if not total and best[n]:
            return
        floor = total
        stable = union
        j = n
        suffix = 0
        for i in range(n - 1, -1, -1):
            while pts[j - 1] - pts[i] > band:
                j -= 1
                suffix |= masks[j]
            hits = prefixes[i] | suffix
            floor = min(floor, value(hits))
            stable &= hits
        core = value(stable)
        for label, rank in zip(
            LABELS,
            ((total, floor, core), (floor, core, total), (core, floor, total)),
            strict=True,
        ):
            old = best[n].get(label)
            if old is None or rank > old[0]:
                best[n][label] = (rank, tuple(pts))

    def visit(pos, locked):
        left = budget - len(pts)
        need = len(keep) - locked
        if not need:
            record()
        if not left:
            return
        mandatory = keep[locked] if need else None
        start = pts[-1] + 1 if pts else menu.first
        # Only these extra boundaries can change which earlier periods can
        # be removed together with a new point in the same cell.
        cuts = [p + band + 1 for p in pts if p + band + 1 > start] if band else []
        pos = bisect_left(ends, start, pos)
        if left == need:
            pos = bisect_left(ends, mandatory, pos)
        for index in range(pos, len(atoms)):
            a, b, mask = atoms[index]
            forced = a == mandatory
            if mandatory is not None and a > mandatory:
                break
            v = a if start <= a else menu.first_in(start, b)
            if v is None:
                continue
            choices = [v]
            if not forced:
                for cut in cuts:
                    if choices[-1] < cut <= b:
                        x = menu.first_in(cut, b)
                        if x is not None:
                            choices.append(x)
            masks.append(mask)
            prefixes.append(prefixes[-1] | mask)
            for x in choices:
                pts.append(x)
                visit(index, locked + forced)
                pts.pop()
            prefixes.pop()
            masks.pop()
            if forced:
                break

    masks = []
    visit(0, 0)
    choices = {}
    current = {}
    for cap, entry in enumerate(best):
        if cap < len(keep):
            continue
        for name, (rank, points) in entry.items():
            if name not in current or rank > current[name][0]:
                current[name] = (rank, points)
        choices[cap] = {k: s for k, (_, s) in current.items()}
    return choices, len(atoms), examined


def survives(jobs, points):
    return {
        k
        for k, (seq, _) in jobs.items()
        if all(any(a <= x <= b for x in points) for a, b in seq)
    }


def replay(jobs, points, band):
    """Direct case-by-case replay, independent of the packed search masks."""

    def mass(names):
        return sum(jobs[k][1] for k in names)

    nominal = survives(jobs, points)
    core = nominal.copy()
    floor = mass(nominal)
    losses = []
    for p in points:
        deleted = [x for x in points if p <= x <= p + band]
        rest = survives(jobs, [x for x in points if x not in deleted])
        core &= rest
        floor = min(floor, mass(rest))
        losses.append((p, deleted, mass(rest), sorted(nominal - rest)))
    return (mass(nominal), floor, mass(core)), sorted(nominal), sorted(core), losses


def reverse_bounds(jobs, menu, budget, band, keep=(), limit=4000000):
    """Independent upper check using deadlines, not membership-cell starts.

    Slide right to an interval end, a retained setting, just before the next
    request, or just outside the band of some later request. Evaluate complete
    cases with per-column bitmaps and right-anchored dropouts.
    """
    validate(jobs, menu, budget, band, keep)
    integer(limit)
    deadlines = sorted({b for row, _ in jobs.values() for _, b in row} | set(keep))
    rows = tuple(jobs.values())
    count = len(rows)
    cols = max((len(row) for row, _ in rows), default=0)
    full = (1 << count) - 1
    best = {k: [None] * 3 for k in range(len(keep), budget + 1)}
    inspected = 0

    def previous(x):
        if menu.values:
            j = bisect_right(menu.values, x)
            return menu.values[j - 1] if j else None
        if x < menu.first:
            return None
        return min(x, menu.last) - (min(x, menu.last) - menu.first) % menu.step

    @lru_cache(maxsize=8192)
    def supports(x):
        bits = [0] * cols
        for j, (seq, _) in enumerate(rows):
            for c, (a, b) in enumerate(seq):
                if a <= x <= b:
                    bits[c] |= 1 << j
        return bits

    # Shorter tuples have no obligation in the remaining columns.
    trivial = tuple(
        sum(1 << j for j, (seq, _) in enumerate(rows) if len(seq) <= c)
        for c in range(cols)
    )

    @lru_cache(maxsize=16384)
    def complete(points):
        if not points:
            return 0
        ans = full
        for c in range(cols):
            mask = trivial[c]
            for x in points:
                mask |= supports(x)[c]
            ans &= mask
            if not ans:
                break
        return ans

    @lru_cache(maxsize=4096)
    def weight(mask):
        return sum(w for j, (_, w) in enumerate(rows) if mask >> j & 1)

    def visit(tail, locks):
        nonlocal inspected
        k = len(tail)
        if not locks:
            inspected += 1
            if limit and inspected > limit:
                raise ValueError("reverse check limit reached. Increase --limit")
            all_cases = complete(tail)
            total = weight(all_cases)
            if total or best[k][0] is None:
                same = all_cases
                minimum = total
                for j, right in enumerate(tail):
                    left = bisect_left(tail, right - band, 0, j)
                    rest = complete(tail[:left] + tail[j + 1 :])
                    same &= rest
                    minimum = min(minimum, weight(rest))
                unchanged = weight(same)
                for i, quality in enumerate(
                    (
                        (total, minimum, unchanged, -k),
                        (minimum, unchanged, total, -k),
                        (unchanged, minimum, total, -k),
                    )
                ):
                    if best[k][i] is None or quality > best[k][i]:
                        best[k][i] = quality
        if k == budget:
            return
        ceiling = tail[0] - 1 if tail else menu.last
        last_lock = keep[locks - 1] if locks else menu.first
        if locks == budget - k:
            choices = {last_lock}
        else:
            choices = set(
                deadlines[
                    bisect_left(deadlines, last_lock) : bisect_right(deadlines, ceiling)
                ]
            )
            if tail:
                choices.add(previous(ceiling))
                for x in tail:
                    choices.add(previous(min(ceiling, x - band - 1)))
        for point in sorted(
            x for x in choices if x is not None and last_lock <= x <= ceiling
        ):
            forced = locks > 0 and point == last_lock
            if forced or any(supports(point)):
                visit((point,) + tail, locks - int(forced))

    visit((), len(keep))
    record = [None] * 3
    bounds = {}
    for n, triples in best.items():
        for j, rank in enumerate(triples):
            if record[j] is None or (rank is not None and rank > record[j]):
                record[j] = rank
        bounds[n] = dict(zip(LABELS, record, strict=True))
    return bounds, inspected


def rank_of(jobs, xs, band, name):
    (nominal, after, core), *_ = replay(jobs, xs, band)
    if name == "ordinary":
        return nominal, after, core, -len(xs)
    if name == "survivors":
        return after, core, nominal, -len(xs)
    check(name == "fixed", "unknown policy")
    return core, after, nominal, -len(xs)


COLUMNS = (
    "case",
    "stimulus",
    "weight",
    "status",
    "run",
    "clock",
    "leading_method",
    "request_ps",
    "first_ps",
    "last_ps",
    "pass_limit",
    "late_limit",
    "closest_ps",
    "max_error_ps",
    "problem",
)
INVENTORY = {"cases.csv", "pins.csv", "plan.json", "index.html"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def packed(data):
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def unique(pairs):
    result = {}
    for name, val in pairs:
        check(name not in result, "repeated field " + name)
        result[name] = val
    return result


def read_folder(folder):
    check(
        folder.is_dir() and not folder.is_symlink(),
        "supply an intact clockplan report folder",
    )
    files = {}
    check(
        {x.name for x in folder.iterdir()} == INVENTORY, "unexpected report inventory"
    )
    for name in sorted(INVENTORY):
        path = folder / name
        check(path.is_file() and not path.is_symlink(), "missing or linked " + name)
        files[name] = path.read_bytes()
    return files


def label(s):
    check(
        isinstance(s, str)
        and re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_./:+@=-]{0,255}", s),
        "invalid case, run or clock name",
    )
    return s


@dataclass(frozen=True)
class Panel:
    jobs: dict
    clocks: dict
    menu: Menu
    keep: tuple
    original: tuple
    source: dict


def panel(files):
    """Bind to a complete v1 report. Raw timing provenance stays with clockplan."""
    doc = json.loads(files["plan.json"], object_pairs_hook=unique)
    check(
        isinstance(doc, dict)
        and doc["schema"] == "silicon-verdict-clock-plan-v1"
        and doc["evidence"] == "conditional_setup_model",
        "expected a v1 setup model",
    )
    check(
        all(type(doc[k]) is type(v) and doc[k] == v for k, v in HOLD.items()),
        "only unapproved, unmeasured plans",
    )
    check(
        doc["files"] == {k: sha(files[k]) for k in INVENTORY - {"plan.json"}},
        "report file changed",
    )
    check(re.fullmatch("[a-f0-9]{64}", doc["input_sha256"]), "missing input identity")
    p = doc["protocol"]
    grid = p["grid"]
    menu = Menu(grid["first"], grid["last"], grid["step"], tuple(grid["menu"]))
    keep = tuple(p["keep"])
    original = tuple(doc["requests_fs"])
    validate({}, menu, len(original), 0, original)
    validate({}, menu, len(original), 0, keep)
    check(set(keep) <= set(original), "missing original preset")
    check(
        doc["budget"] is None or len(original) <= integer(doc["budget"]), "over budget"
    )
    for key in ("setup_only", "common", "reversal"):
        check(type(p[key]) is bool, "invalid protocol")
    integer(p["model"])
    integer(p["delivery"])
    if p.get("rate") is not None:
        integer(p["rate"], 1)
        integer(p["guard"])
    else:
        check(integer(p.get("guard", 0)) == 0, "reader without rate")
    reader = csv.reader(
        io.StringIO(files["cases.csv"].decode("utf-8"), newline=""), strict=True
    )
    check(tuple(next(reader, ())) == COLUMNS, "wrong cases table")
    meta = {}
    groups = defaultdict(dict)
    runs = defaultdict(set)
    links = {}
    for entries in reader:
        check(len(entries) == len(COLUMNS), "incomplete cases row")
        row = dict(zip(COLUMNS, entries, strict=True))
        tag, run, group = (label(row[k]) for k in ("case", "run", "clock"))
        check(
            run not in runs[tag] and links.setdefault(run, group) == group,
            "repeated or changed run",
        )
        runs[tag].add(run)
        check(not p["common"] or group == "common", "inconsistent common clock")
        status = row["status"]
        check(status in ("covered", "budget", "blocked"), "unknown status")
        check(
            bool(row["problem"]) == (status == "blocked"),
            "case problem and state disagree",
        )
        check(re.fullmatch(r"[1-9][0-9]*", row["weight"]), "invalid weight")
        identity = (int(row["weight"]), status, label(row["stimulus"]))
        check(
            meta.setdefault(tag, identity) == identity,
            "conflicting weight, status or stimulus",
        )
        check(
            bool(row["request_ps"]) == (status == "covered"),
            "selected request mismatch",
        )
        if status == "blocked":
            continue
        lo, hi = fs(row["first_ps"]), fs(row["last_ps"])
        request = fs(row["request_ps"]) if row["request_ps"] else None
        item = (lo, hi, request)
        check(
            groups[tag].setdefault(group, item) == item,
            "same clock has different windows",
        )
        if request is not None:
            check(request in original and lo <= request <= hi, "request outside window")
    check(
        links
        and len(meta) == integer(doc["cases"], 1)
        and all(t == links.keys() for t in runs.values()),
        "missing case or run",
    )
    jobs = {}
    clocks = {}
    weights = Counter()
    counts = Counter()
    for name, (mass, state, _) in sorted(meta.items()):
        counts[state] += 1
        weights[state] += mass
        if state != "blocked":
            clocks[name] = tuple(sorted(groups[name]))
            jobs[name] = (tuple(groups[name][c][:2] for c in clocks[name]), mass)
    for state in ("blocked", "covered", "budget"):
        check(
            integer(doc[state + "_cases"]) == counts[state]
            and integer(doc[state + "_weight"]) == weights[state],
            "wrong " + state + " totals",
        )
    total = integer(doc["total_weight"], 1)
    check(total == sum(weights.values()), "wrong denominator")
    validate(jobs, menu, len(original), 0, keep)
    check(
        survives(jobs, original)
        == {k for k, (_, status, _) in meta.items() if status == "covered"},
        "original schedule disagrees with windows",
    )
    details = {
        "report_sha256": sha(files["plan.json"]),
        "input_sha256": doc["input_sha256"],
        "all_cases": len(meta),
        "blocked_cases": counts["blocked"],
        "total_weight": str(total),
        "eligible_weight": str(total - weights["blocked"]),
        "model_fs": str(p["model"]),
        "delivery_fs": str(p["delivery"]),
        "setup_only": p["setup_only"],
        "unknown_hold_rows": integer(doc["unknown_hold_rows"]),
        "rate_gsps": None if p.get("rate") is None else str(p["rate"]),
        "reader_fs": str(p.get("guard", 0)),
        "kept_fs": [str(x) for x in keep],
        "reversal": p["reversal"],
        "common": p["common"],
    }
    return Panel(jobs, clocks, menu, keep, original, details)


def describe(data, points, band):
    quality, selected, core, losses = replay(data.jobs, points, band)
    # A coverage claim requires running every matching backup in advance.
    allocations = {}
    for name in selected:
        seq, w = data.jobs[name]
        assignments = {
            label: [str(p) for p in points if a <= p <= b]
            for label, (a, b) in zip(data.clocks[name], seq, strict=True)
        }
        allocations[name] = {"weight": str(w), "clocks": assignments}
    return {
        "requests_fs": [str(p) for p in points],
        "weight": str(quality[0]),
        "minimum_weight": str(quality[1]),
        "fixed_weight": str(quality[2]),
        "fixed_cases": core,
        "hits": allocations,
        "group_hits": sum(
            len(xs) for case in allocations.values() for xs in case["clocks"].values()
        ),
        "losses": [
            {
                "from_fs": str(p),
                "removed_fs": list(map(str, group)),
                "weight": str(w),
                "lost": lost,
            }
            for p, group, w, lost in losses
        ],
    }


def analyse(data, budget, band, release=False, limit=4000000):
    """Return both witnesses and an independently enumerated score bound."""
    keep = () if release else data.keep
    pick, cells, forward = search(data.jobs, data.menu, budget, band, keep, limit)
    bounds, backward = reverse_bounds(data.jobs, data.menu, budget, band, keep, limit)
    check(pick.keys() == bounds.keys(), "different budget range")
    schedules = {}
    ids = {}

    def add(xs):
        if xs not in ids:
            key = "s" + str(len(ids))
            ids[xs] = key
            schedules[key] = describe(data, xs, band)
        return ids[xs]

    original = add(data.original)
    policies = {}
    for cap, row in pick.items():
        policies[str(cap)] = {}
        for name in LABELS:
            xs = row[name]
            check(
                tuple(sorted(set(xs))) == xs
                and set(keep) <= set(xs)
                and len(xs) <= cap
                and all(data.menu.contains(x) for x in xs),
                "infeasible schedule",
            )
            check(
                rank_of(data.jobs, xs, band, name) == bounds[cap][name],
                "reverse search disagrees with schedule",
            )
            policies[str(cap)][name] = add(xs)
    return {
        "schema": "sv-reserve-1",
        "evidence": "conditional_setup_model",
        **HOLD,
        "source": data.source,
        "budget": budget,
        "band_fs": str(band),
        "release": release,
        "original": original,
        "schedules": schedules,
        "choices": policies,
        "search": {"cells": cells, "forward": forward, "reverse": backward},
    }


def intervals(rows, band):
    """Closed real intervals of left edges which erase at least one group."""
    failed = []
    for a, b in sorted((max(xs) - band, min(xs)) for xs in rows):
        if a > b:
            continue
        if failed and a <= failed[-1][1]:
            failed[-1] = (failed[-1][0], max(b, failed[-1][1]))
        else:
            failed.append((a, b))
    return failed


def thin(groups, band):
    """Fewest case-group requests preserving the entire loss response.

    It is enough to retain the extremes. A single request is enough iff the
    complete band-start interval that deletes it is already a failure of the
    case. Independent choices are valid because failures combine by union.
    """
    integer(band)
    groups = {key: tuple(map(int, xs)) for key, xs in groups.items()}
    covered = intervals(groups.values(), band)
    trimmed = {}
    for key, xs in groups.items():
        solo = next(
            (
                x
                for x in sorted(xs)
                if any(a <= x - band and x <= b for a, b in covered)
            ),
            None,
        )
        trimmed[key] = (solo,) if solo is not None else (min(xs), max(xs))
    check(intervals(trimmed.values(), band) == covered, "lost a rejection pattern")
    return trimmed


def roster(doc, policy):
    """Export only the indispensable modeled observations at the chosen settings."""
    band = int(doc["band_fs"])
    key = doc["choices"][str(doc["budget"])][policy]
    plan = doc["schedules"][key]
    report_id = sha(packed(doc))
    lines = io.StringIO(newline="")
    writer = csv.writer(lines, lineterminator="\n")
    writer.writerow(
        (
            "case",
            "clock_group",
            "request_ps",
            "survives_every_band",
            "policy",
            "band_ps",
            "result_sha256",
            "decision",
        )
    )
    for name, case in sorted(plan["hits"].items()):
        kept = thin(case["clocks"], band)
        for group, points in sorted(kept.items()):
            for p in points:
                writer.writerow(
                    (
                        name,
                        group,
                        ps(p),
                        int(name in plan["fixed_cases"]),
                        policy,
                        ps(band),
                        report_id,
                        "HOLD",
                    )
                )
    return lines.getvalue().encode()


def summary(doc):
    total = int(doc["source"]["total_weight"])
    msg = [
        "Calibration loss study · timing model · HOLD",
        "No measurements. No equipment commands.",
        f"Reject one closed band of {ps(int(doc['band_fs']))} ps. Count all {total} units of weight.",
        "Plan          No loss | Least remaining | Same cases | Requests (ps)",
    ]
    options = {"original": doc["original"], **doc["choices"][str(doc["budget"])]}
    for name, key in options.items():
        item = doc["schedules"][key]
        values = [
            str(Fraction(int(item[field]), total))
            for field in ("weight", "minimum_weight", "fixed_weight")
        ]
        msg.append(
            f"{name:<14}"
            + " | ".join(
                [*values, ", ".join(ps(int(p)) for p in item["requests_fs"]) or "none"]
            )
        )
    if doc["source"]["setup_only"]:
        msg.append("Setup only. Missing hold evidence was permitted.")
    msg.append(
        "The original is shown at its original cost. Other rows use the new budget."
    )
    msg.append(
        "Collect every listed hit or the equivalent compact roster. Each hit requires all linked runs."
    )
    return "\n".join(msg)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, help="intact clockplan report directory")
    cli.add_argument(
        "--budget",
        type=int,
        help="maximum distinct settings, including retained periods",
    )
    cli.add_argument(
        "--band-ps",
        help="inclusive span of one lost calibration band, default 0 for a single setting",
    )
    cli.add_argument(
        "--release", action="store_true", help="let previously retained settings move"
    )
    cli.add_argument(
        "--limit",
        type=int,
        default=4000000,
        help="maximum witnesses per search. 0 removes this limit",
    )
    group = cli.add_mutually_exclusive_group()
    group.add_argument(
        "--out", type=Path, help="new result file outside the original folder"
    )
    group.add_argument(
        "--verify", type=Path, help="recompute and byte-check an existing result"
    )
    cli.add_argument(
        "--roster",
        type=Path,
        help="new compact, model-only CSV outside the report folder",
    )
    cli.add_argument(
        "--policy", choices=LABELS, help="choose the roster objective explicitly"
    )
    args = cli.parse_args()
    try:
        check(
            bool(args.roster) == bool(args.policy), "use --roster and --policy together"
        )
        if args.roster:
            check(
                args.folder.resolve() not in args.roster.resolve().parents,
                "save outside the original report folder",
            )
            check(
                not args.roster.exists() and not args.roster.is_symlink(),
                "use a new roster file",
            )
            check(
                not args.out or args.out.resolve() != args.roster.resolve(),
                "use separate outputs",
            )
        data = panel(read_folder(args.folder))
        if args.verify:
            check(
                args.budget is args.band_ps is None and not args.release,
                "verification takes no new policy options",
            )
            expected = args.verify.read_bytes()
            prior = json.loads(expected, object_pairs_hook=unique)
            check(
                prior["schema"] == "sv-reserve-1" and prior["source"] == data.source,
                "different source or report",
            )
            check(type(prior["release"]) is bool, "invalid release flag")
            budget, band, release = (
                prior["budget"],
                int(prior["band_fs"]),
                prior["release"],
            )
        else:
            check(args.budget is not None, "provide --budget or --verify")
            budget, band, release = (
                args.budget,
                fs(args.band_ps if args.band_ps is not None else "0"),
                args.release,
            )
            if args.out:
                check(
                    args.folder.resolve() not in args.out.resolve().parents,
                    "save outside the original report folder",
                )
                check(
                    not args.out.exists() and not args.out.is_symlink(),
                    "choose a new result file",
                )
        answer = analyse(data, budget, band, release, args.limit)
        blob = packed(answer)
        if args.verify:
            check(expected == blob, "changed results or policy")
        if args.out:
            with args.out.open("xb") as dest:
                dest.write(blob)
            check(args.out.read_bytes() == blob, "file readback failed")
        if args.roster:
            compact = roster(answer, args.policy)
            with args.roster.open("xb") as dest:
                dest.write(compact)
            check(args.roster.read_bytes() == compact, "roster readback failed")
            print(
                "Compact model roster",
                compact.count(b"\n") - 1,
                "case-group requests, SHA-256",
                sha(compact),
            )
        print(summary(answer))
        print("Two searches agree. SHA-256", sha(blob))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
        csv.Error,
    ) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
