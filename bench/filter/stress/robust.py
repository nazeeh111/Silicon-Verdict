"""Exact worst excess, tolerable wire error and minimum sets of reports.

Public objects use positive integer ps for fixed terms and nonnegative
integer ps for wire terms. Times and scales are evaluated as fractions.
A row maps each required placement to the list of lines, or () if unknown.
"""

import itertools
import sys
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from sdf import hull, need, value

MAIN = (Q(4, 5), Q(6, 5))
WIDE = (Q(1, 2), Q(3, 2))
ONE = Q(1, 100)
ALLOWANCE = Q(201, 10000)


def envelope(row):
    return tuple(line for x, line in hull(z for lines in row.values() for z in lines))


def score(lines, x):
    return max(value(line, x) for line in lines)


def validate(jobs, band, rho):
    need(len(jobs) >= 2 and Q(0) < band[0] <= band[1] and 0 <= rho <= 1, "domain")
    for name, row in jobs.items():
        need(type(name) is str and name and row, "design row")
        for job, lines in row.items():
            need(type(job) is str and job, "job name")
            for a, b in lines:
                need(
                    type(a) is type(b) is int and a > 0 and b >= 0,
                    "nonnegative ps model",
                )


def extreme(chosen, rival, band, rho, ends_only=False):
    """Max ratio and a witness. Only kinks in the denominator are needed."""
    lo, hi = band
    points = {lo, hi}
    if rho < 1 and not ends_only:
        for x, _ in hull(rival):
            t = x / (1 - rho)
            if lo < t < hi:
                points.add(t)

    def ratio(t):
        return Q(score(chosen, t * (1 + rho)), score(rival, t * (1 - rho)))

    loss, at = max(((ratio(t), t) for t in sorted(points)), key=lambda p: p[0])
    return loss, at


def assessment(jobs, name, band=MAIN, rho=Q(0), ends_only=False):
    """Tight upper bound for a fixed choice. Missing jobs have no upper limit."""
    if not all(jobs[name].values()):
        return {"state": "incomplete", "design": name}
    chosen = envelope(jobs[name])
    limiting = None
    for other, row in jobs.items():
        if other == name:
            continue
        rivals = envelope(row)
        if not rivals:
            return {"state": "unseen", "design": name, "rival": other}
        factor, x = extreme(chosen, rivals, band, rho, ends_only)
        if limiting is None or limiting[0] < factor:
            limiting = (factor, other, x)
    factor, other, x = limiting
    hi = x * (1 + rho)
    lo = x * (1 - rho)

    def witness(lineup, scale):
        p, s, ab = max(
            (
                (value(line, scale), s, line)
                for s, values in jobs[lineup].items()
                for line in values
            ),
            key=lambda t: t[0],
        )
        return {"job": s, "line": list(ab), "time_ps": str(p)}

    return {
        "state": "bounded",
        "design": name,
        "rival": other,
        "scale": str(x),
        "versus": str(factor),
        "excess": str(max(factor - 1, Q(0))),
        "upper": witness(name, hi),
        "lower": witness(other, lo),
    }


def choose(jobs, band=MAIN, rho=Q(0), ends_only=False):
    validate(jobs, band, rho)
    rows = [assessment(jobs, name, band, rho, ends_only) for name in jobs]
    bounded = [r for r in rows if r["state"] == "bounded"]
    if not bounded:
        return {"choice": None, "excess": None, "rows": rows}
    best = min(bounded, key=lambda row: Q(row["excess"]))
    return {"choice": best["design"], "excess": best["excess"], "rows": rows}


def acceptable(row, tolerance):
    return row["state"] == "bounded" and Q(row["versus"]) <= 1 + tolerance


def radius(jobs, name, band=MAIN, tolerance=Q(0)):
    """Largest safe local radius in [0,1], exact. None means failure already at 0.

    For a chosen path a+b*x and rival c+d*x, require
      a + b*x*(1+r) <= k*(c + d*x*(1-r)).
    Put t=1/x. Each rival line supplies an affine upper bound on r
    in t. Any rival line suffices. Minimize their maximum on the
    reciprocal interval for each chosen path and each rival design.
    """
    need(tolerance >= 0, "negative tolerance")
    if not acceptable(assessment(jobs, name, band), tolerance):
        return None
    lo, hi = Q(1, band[1]), Q(1, band[0])
    k = 1 + tolerance
    best = Q(1)
    why = None
    for rival, row in jobs.items():
        if rival == name:
            continue
        rivals = envelope(row)
        for a, b in envelope(jobs[name]):
            # A constant, already sufficient rival is independent of r.
            if not b and any(not d and a <= k * c for c, d in rivals):
                continue
            lines = []
            for c, d in rivals:
                den = b + k * d
                if den:
                    lines.append((Q(k * d - b, den), Q(k * c - a, den)))
            need(lines, "unbounded requirement")
            tests = {lo, hi}
            tests.update(t for t, _ in hull(lines) if lo < t < hi)
            m, t = min((score(lines, u), u) for u in tests)
            if m < best:
                best = m
                why = {"rival": rival, "scale": str(1 / t), "line": [a, b]}
    need(
        best >= 0 and acceptable(assessment(jobs, name, band, best), tolerance),
        "incorrect radius",
    )
    if best < 1:
        need(
            not acceptable(assessment(jobs, name, band, (best + 1) / 2), tolerance),
            "radius nontight",
        )
    return {"radius": str(best), "boundary": why}


def fewest(chosen, other, band, rho, tolerance, initial=(), *, cap=120000):
    """Solve one rival independently. A violation generates a necessary branch.

    At a failed scale every successful extension must add at least one
    job that lifts this rival to the required level at that very scale.
    This is exact even if a job covers a disconnected set of scales.
    """
    known = {s: lines for s, lines in other.items() if lines}
    required = frozenset(initial)
    need(required <= known.keys(), "unavailable retained report")
    best = None
    visited = set()

    def search(use):
        nonlocal best
        if use in visited or best is not None and len(use) >= len(best):
            return
        need(len(visited) < cap, "minimum search budget reached")
        visited.add(use)
        if use:
            opponent = envelope({s: v for s, v in known.items() if s in use})
            factor, x = extreme(chosen, opponent, band, rho)
            if factor <= 1 + tolerance:
                best = use
                return
        else:
            x = band[0]
        here = score(chosen, x * (1 + rho))
        for s, lines in known.items():
            if s not in use and (1 + tolerance) * score(lines, x * (1 - rho)) >= here:
                search(use | {s})

    search(required)
    if best is None:
        return None
    return [s for s in known if s in best and s not in required]


def minimum(jobs, name, band=MAIN, rho=Q(0), tolerance=Q(0), retained=None):
    """Fewest additional records to prove a fixed choice, given free retained jobs."""
    if not acceptable(assessment(jobs, name, band, rho), tolerance):
        return None
    chosen = envelope(jobs[name])
    cost = 0
    add = {}
    for other, row in jobs.items():
        free = (
            set()
            if retained is None
            else {s for s, lines in retained[other].items() if lines}
        )
        if retained is not None:
            need(
                all(row[s] == retained[other][s] for s in free), "inconsistent baseline"
            )
        if other == name:
            use = [s for s in row if s not in free]
        else:
            use = fewest(chosen, row, band, rho, tolerance, free)
        need(use is not None, "report search failed")
        add[other] = use
        cost += len(use)
    return {"jobs": cost, "add": add}


def crossings(jobs, band):
    """Partition the band into point and open interval winner sets at r=0."""
    lo, hi = band
    rows = {m: envelope(row) for m, row in jobs.items()}
    need(all(all(v.values()) for v in jobs.values()), "complete table required")
    segments = {lo, hi}
    labels = [line for seq in rows.values() for line in seq]
    for (a, b), (c, d) in itertools.combinations(labels, 2):
        if b != d:
            x = Q(a - c, d - b)
            if lo < x < hi:
                segments.add(x)

    def best(x):
        p = {m: score(vals, x) for m, vals in rows.items()}
        low = min(p.values())
        return tuple(m for m, z in p.items() if z == low)

    sequence = []
    prev = None
    for x in sorted(segments):
        samples = [x] if prev is None else [(prev + x) / 2, x]
        for t in samples:
            winner = best(t)
            if not sequence or sequence[-1]["winners"] != list(winner):
                sequence.append({"scale": str(t), "winners": list(winner)})
        prev = x
    return sequence
