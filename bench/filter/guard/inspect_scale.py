"""Verify simultaneous scale limits and minimum effort without using the planner."""

import csv
import json
import sys
from bisect import bisect_left, bisect_right
from fractions import Fraction as Q
from math import ceil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import read_schedule as io

M = 10**6
need = io.require


def price(x, y, multiplier, common, separate):
    """Examine candidate tasks from hardest down. Either an ordinary job can
    cover this and every easier task, or the matching job is mandatory.
    """
    jobs = sorted((v, w, s) for s, (w, v) in y.items())
    levels = [v for v, _, _ in jobs]
    minima = [float("inf")] * (len(jobs) + 1)
    for j in reversed(range(len(jobs))):
        minima[j] = min(minima[j + 1], jobs[j][1])
    cost = 0
    lower = float("inf")
    strongest = 0
    for v, s in sorted(((v, s) for s, (_, v) in x.items()), reverse=True):
        ordinary = v * multiplier * common
        if strongest >= ordinary:
            lower = min(lower, cost)
            break
        lower = min(lower, cost + minima[bisect_left(levels, ordinary)])
        if separate or s not in y or y[s][1] < v * multiplier:
            break
        cost += y[s][0]
        strongest = max(strongest, y[s][1])
    else:
        lower = min(cost, lower)
    return lower


def render(value):
    if value < 0:
        return None
    return {
        "fraction": str(value),
        "inclusive": value != 1,
        "max_integer_ppm": min(M - 1, (M * value.numerator) // value.denominator),
    }


def row_data(i, rows, q, e, r, split):
    x = rows[i]
    unfinished = [t for t, (_, v) in x.items() if v is None]
    rivals = {
        k: {t: (w, v) for t, (w, v) in line.items() if v is not None}
        for k, line in rows.items()
        if k != i
    }
    blank = [k for k, v in rivals.items() if not v]
    if unfinished or blank:
        return {"unbounded": True, "unfinished": unfinished, "unobserved_rivals": blank}
    high = 1 + r
    low = 1 - r
    le = 1 - e
    he = 1 + e
    attack = None
    worst = Q(0)
    max_e = Q(1)
    max_r = Q(1)
    for j, other in rivals.items():
        # Direct check at the endpoints with one case high. For the
        # opposing row all but the matched case move down. Its maximum
        # therefore uses only that case or its best nonmatching case.
        order = sorted(((v, s) for s, (_, v) in other.items()), reverse=True)
        for s, (_, v) in x.items():
            aligned = Q(0) if split or s not in other else other[s][1]
            if split or s != order[0][1]:
                off = order[0][0]
            else:
                off = order[1][0] if len(order) > 1 else Q(0)
            a = high * v
            b = max(high * aligned, low * off)
            damage = a * he / (b * le) - 1
            if damage > worst:
                worst = damage
                attack = [j, s]
            max_e = min(max_e, (b * q - a) / (b * q + a))
            if aligned * le * q < v * he:
                max_r = min(max_r, (off * le * q - v * he) / (off * le * q + v * he))
    record = {
        "unbounded": False,
        "excess": str(worst),
        "witness_rival_case": attack,
        "local_radius": render(max_e),
        "common_radius": render(max_r),
        "limit_needed_ppm": ceil(worst * M),
    }
    if 1 + worst <= q:
        record["effort"] = sum(w for w, _ in x.values())
        for rival in rivals.values():
            m = price(x, rival, he / (le * q), high / low, split)
            need(type(m) is int)
            record["effort"] += m
    return record


def subset(rows, selected, kept, q, e, r, split, amount):
    need(type(kept) is dict and set(kept) == set(rows))
    total = 0
    items = {}
    for j, listed in kept.items():
        need(type(listed) is list and listed)
        codes = set(listed)
        need(listed == [s for s in rows[j] if s in codes])
        items[j] = {}
        for s in listed:
            w, v = rows[j][s]
            need(v is not None)
            items[j][s] = w, v
            total += w
    need(set(items[selected]) == set(rows[selected]) and total == amount)
    # Every candidate case must be covered by at least one actual witness.
    for j, y in items.items():
        if j == selected:
            continue
        peak = max(v for w, v in y.values())
        for s, (_, v) in items[selected].items():
            aligned = 0 if split or s not in y else y[s][1]
            need(
                v * (1 + e) * (1 + r)
                <= q * (1 - e) * max(peak * (1 - r), aligned * (1 + r))
            )


def verify(raw, doc, limit=20100, local=0, common=0, separate=False, fixed=None):
    jobs, text = io.parse(raw)
    need(2 <= len(jobs) <= 64 and sum(map(len, jobs.values())) <= 4096)
    need(all(type(x) is int for x in (limit, local, common)))
    need(
        0 <= limit <= 10 * M
        and 0 <= common < M
        and 0 <= local < M
        and type(separate) is bool
    )
    need(fixed is None or fixed in jobs)
    rows = {name: {s: (w, v) for s, w, v in line} for name, line in jobs.items()}
    q, e, r = 1 + Q(limit, M), Q(local, M), Q(common, M)
    records = {}
    budgets = []
    options = []
    for index, i in enumerate(rows):
        res = row_data(i, rows, q, e, r, separate)
        records[i] = res
        if "effort" in res:
            if fixed is None or i == fixed:
                options.append((res["effort"], Q(res["excess"]), index, i))
            # Count the jobs in a least-price subset chosen with the declared
            # tie rule. Do this independently of the cost lower bound.
            n = len(rows[i])
            for j, row in rows.items():
                if i == j:
                    continue
                y = {s: (w, v) for s, (w, v) in row.items() if v is not None}
                n += len(pick(rows[i], y, q, e, r, separate))
            res["jobs"] = n
        if (fixed is None or i == fixed) and not res["unbounded"]:
            budgets.append(res["limit_needed_ppm"])
    winner = None
    evidence = None
    if options:
        fee, _, _, winner = min(options)
        evidence = {winner: list(rows[winner])}
        for j, row in rows.items():
            if j != winner:
                y = {s: (w, v) for s, (w, v) in row.items() if v is not None}
                evidence[j] = pick(rows[winner], y, q, e, r, separate)
        subset(rows, winner, evidence, q, e, r, separate, fee)
    truth = {
        "format": "matched-cases-1",
        "menu": text,
        "limit_ppm": limit,
        "local_ppm": local,
        "common_ppm": common,
        "separate": separate,
        "fixed": fixed,
        "candidates": records,
        "minimum_limit_ppm": min(budgets, default=None),
        "status": "abstain" if winner is None else "choose",
        "choice": winner,
        "keep": evidence,
    }
    need(
        json.dumps(doc, sort_keys=True, allow_nan=False)
        == json.dumps(truth, sort_keys=True, allow_nan=False)
    )
    return winner


def pick(x, y, q, e, r, split):
    # Check deterministic ties separately from the descending price proof.
    # Sort the required candidate costs. For a discounted maximum covering
    # k small jobs, the remaining labels are mandatory.
    demand = sorted((v * (1 + e) * (1 + r), s) for s, (_, v) in x.items())
    last = len(demand)
    required = {}
    charge = [0]
    index = []
    for v, s in reversed(demand):
        if split or s not in y or y[s][1] * (1 - e) * q * (1 + r) < v:
            break
        required[s] = len(index)
        index.append(s)
        charge.append(charge[-1] + y[s][0])
    amounts = [v for v, _ in demand]
    offers = []
    for k, (s, (w, v)) in enumerate(y.items()):
        high = v * q * (1 - e) * (1 - r)
        n = last - bisect_right(amounts, high)
        if n <= len(index):
            offers.append(
                (charge[n] + (w if required.get(s, last) >= n else 0), k, n, s)
            )
    _, _, n, s = min(offers)
    ids = set(index[:n]) | {s}
    return [t for t in y if t in ids]


def main():
    c = io.Command(description=__doc__, allow_abbrev=False)
    c.add_argument("menu", type=Path)
    c.add_argument("proof", type=Path)
    for name in ["limit", "local", "common", "fixed"]:
        c.add_argument("--" + name, action="append")
    group = c.add_mutually_exclusive_group(required=True)
    group.add_argument("--matched", action="store_true")
    group.add_argument("--separate", action="store_true")
    args = c.parse_args()
    try:

        def item(v, default):
            need(len(v or []) <= 1)
            return v[0] if v else default

        need(
            args.menu.stat().st_size <= 3_000_000
            and args.proof.stat().st_size < 4_000_000
        )
        doc = json.loads(args.proof.read_bytes(), object_pairs_hook=io.unique)
        name = verify(
            args.menu.read_text(encoding="utf8"),
            doc,
            io.below(0, 10 * M, item(args.limit, "20100")),
            io.below(0, M - 1, item(args.local, "0")),
            io.below(0, M - 1, item(args.common, "0")),
            args.separate,
            item(args.fixed, None),
        )
        print("VERIFIED.", "Choose " + name if name else "ABSTAIN.")
        return 0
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
            "REJECTED. Use the original table, assumption flags and receipt.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
