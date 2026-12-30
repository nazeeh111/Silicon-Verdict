"""Independent reader for a weighted maximum-over-jobs decision.

Run with Python 3.11+ and no installed packages. This module never runs jobs.
"""

import argparse
import csv
import io
import json
import re
import sys
from fractions import Fraction
from math import ceil
from pathlib import Path

M = 1_000_000
NAMES = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_ .()+/-]{0,39}")
SCORE = re.compile(r"(?:[0-9]{1,80}\.[0-9]{1,40}|[0-9]{1,120}(?:/[1-9][0-9]{0,79})?)")


def require(v):
    if not v:
        raise ValueError("not a certificate for this table")


def unique(kv):
    require(len(dict(kv)) == len(kv))
    return dict(kv)


def below(a, b, x):
    require(re.fullmatch(r"0|[1-9][0-9]{0,11}", x))
    q = int(x)
    require(a <= q <= b)
    return q


def parse(raw):
    require(len(raw) <= 3_000_000)
    source = csv.reader(io.StringIO(raw.removeprefix("\ufeff")), strict=True)
    head = "design,job,effort,period"
    require(next(source, []) == head.split(","))
    seen = {}
    ids = set()
    jobs = {}
    for row in source:
        if row:
            m, j, c, v = map(str.strip, row)
            require(NAMES.fullmatch(m) and NAMES.fullmatch(j))
            require(m == seen.setdefault(m.lower(), m))
            require((m, j.lower()) not in ids)
            ids.add((m, j.lower()))
            require(not v or SCORE.fullmatch(v))
            price = below(1, M, c)
            observed = Fraction(v) if v else None
            require(observed is None or observed > 0)
            jobs.setdefault(m, []).append((j, price, observed))
    require(2 <= len(jobs) <= 512 and len(ids) <= 10000)
    canonical = (
        head
        + "\n"
        + "".join(
            f"{m},{j},{c},{p or ''}\n" for m, line in jobs.items() for j, c, p in line
        )
    )
    return jobs, canonical


def check(raw, limit, doc):
    require(type(limit) is int and 0 <= limit <= 10 * M)
    jobs, menu = parse(raw)
    q = Fraction(M + limit, M)
    # Use one summary per unfinished row. Threshold comparisons use cross
    # products, not the decimal bounds an interface may show.
    largest = {
        m: max((v or Fraction(0) for _, _, v in line)) for m, line in jobs.items()
    }
    missing = {m: [(fee, s) for s, fee, v in r if v is None] for m, r in jobs.items()}
    unopened = [m for m in jobs if largest[m] == 0]
    complete = [m for m in jobs if not missing[m]]
    first = min(complete, key=largest.get, default=None)
    u = largest[first] if first is not None else None
    costs = {m: sum(x for x, _ in r) for m, r in missing.items()}
    uncertain = [m for m in jobs if u is None or largest[m] * q < u]
    require(all(missing[m] for m in uncertain))
    # The same price can be forced by a delayed large result on each
    # uncertain row. Every other row can be ignored from this history.
    high = sum(costs[m] for m in uncertain)
    # If option t is to be returned, all its jobs are needed. For any
    # rival below its best possible threshold, buy the cheapest missing
    # answer and let that one answer be sufficient, if available.
    optimistic = {}
    for t in jobs:
        target = largest[t]
        if u is not None and target > q * u:
            continue
        need = {m for m, v in largest.items() if v * q < target}
        need.update(unopened)
        need.discard(t)
        require(all(missing[m] for m in need))
        optimistic[t] = costs[t] + sum(min(missing[m])[0] for m in need)
    candidate = min(optimistic, key=optimistic.get)
    low = optimistic[candidate]
    require(0 <= low <= high)
    # Exhibit a completion attaining the best-case lower bound. Only
    # assert its certificate, not that this is the default query order.
    tiny = min((v for v in largest.values() if v), default=Fraction(1)) / 2
    possible = max(tiny, largest[candidate])
    fee = costs[candidate]
    for m, floor in largest.items():
        if m != candidate and floor * q < possible:
            fee += min(missing[m])[0]
    require(fee == low)
    action = None
    if uncertain:
        target = min(uncertain, key=largest.get)
        action = [target, min(missing[target], key=lambda x: x[0])[1]]
    can_stop = None
    if not unopened and first is not None:
        can_stop = ceil(M * (u / min(largest.values()) - 1))
    expected = {
        "format": "filter-race-2",
        "menu": menu,
        "limit_ppm": limit,
        "status": "test" if uncertain else "choose",
        "choice": None if uncertain else first,
        "next": action,
        "completed_best": first,
        "minimum_stop_ppm": can_stop,
        "lower": {m: str(x) for m, x in largest.items()},
        "favorable_choice": candidate,
        "best_case_effort": low,
        "worst_case_effort": high,
        "unresolved": uncertain,
    }
    require(
        json.dumps(expected, sort_keys=True)
        == json.dumps(doc, sort_keys=True, allow_nan=False)
    )
    return (
        f"VERIFIED. Additional effort from {low} in a favorable certificate to {high} in the worst case. "
        + (
            "Continue testing."
            if action
            else "Choose " + first + " under the specified finite menu."
        )
    )


class Command(argparse.ArgumentParser):
    def error(self, message):
        self.exit(1, "REJECTED. Supply the original table, proof and a single limit.\n")


def main():
    cmd = Command(description=__doc__, allow_abbrev=False)
    cmd.add_argument("menu", type=Path)
    cmd.add_argument("certificate", type=Path)
    cmd.add_argument("--limit", action="append")
    args = cmd.parse_args()
    try:
        require(
            args.menu.stat().st_size <= 3000000
            and args.certificate.stat().st_size < 4000000
        )
        require(len(args.limit or []) <= 1)
        limit = below(0, 10 * M, args.limit[0]) if args.limit else 20100
        receipt = json.loads(args.certificate.read_bytes(), object_pairs_hook=unique)
        print(check(args.menu.read_text(encoding="utf8"), limit, receipt))
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        UnicodeError,
        ArithmeticError,
        OSError,
        csv.Error,
        RecursionError,
    ):
        print(
            "REJECTED. Check table, reported periods, limit and proof.", file=sys.stderr
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
