"""Reference enumeration over counters, possible readings and common scenarios."""

import unittest
from fractions import Fraction as F
from itertools import combinations_with_replacement, product
from random import Random

from .decision import margins
from .menu import advise, clash


def enumeration(profiles, model, noise):
    # Direct counting. No algebraic parametrization, slopes or interval calls.
    n = len(next(iter(profiles)))
    names = list(next(iter(model.values())))
    costs = []
    for i, table in enumerate(profiles):
        price = {
            k: [
                F(sum(table[j] * entry[k][j] for j in table), sum(table.values()))
                for entry in model.values()
            ]
            for k in names
        }
        costs.append(
            [
                max(
                    a - b
                    for other in names
                    for a, b in zip(price[k], price[other], strict=True)
                )
                for k in names
            ]
        )

    def loss(pool):
        return min(max(costs[q][action] for q in pool) for action in range(len(names)))

    optimum = []
    for binary in product((0, 1), repeat=n):
        pools = {}
        counts = []
        for j, profile in enumerate(profiles):
            true = sum(x * t for x, t in zip(profile.values(), binary, strict=True))
            counts.append(true)
            for read in range(max(true - noise, 0), true + noise + 1):
                pools.setdefault(read, []).append(j)
        optimum.append((max(map(loss, pools.values())), max(counts), sum(binary)))
    return (
        loss(range(len(profiles))),
        min(optimum)[0],
        max(loss([i]) for i in range(len(profiles))),
        optimum,
    )


def tables(half):
    return [
        {
            format(u, "03b"): (j if u.bit_count() % 2 == 0 else half - j)
            for u in range(8)
        }
        for j in range(half + 1)
    ]


class MenuTests(unittest.TestCase):
    def test_cover(self):
        options = [None, *combinations_with_replacement(range(2, 8), 2)]
        for spans in combinations_with_replacement(options, 4):
            bad = [
                (j - i, i, j)
                for i in range(2, 8)
                for j in range(i, 8)
                if not any(s is not None and s[0] <= i and s[1] >= j for s in spans)
            ]
            self.assertEqual(
                clash(2, 7, dict(enumerate(spans))), min(bad, default=None)
            )

    def test_full_brute(self):
        random = Random(77777)
        for i in range(25):
            profiles = tables(1 + i % 6)
            mode = {
                str(s): {
                    c: {k: random.randrange(30) for k in profiles[0]}
                    for c in "ABCD"[: 2 + i % 3]
                }
                for s in range(1 + i % 3)
            }
            err = i % 5
            now, meter, complete_case, all_counters = enumeration(profiles, mode, err)
            for cap in {meter, now, complete_case, F(0)}:
                actual = advise(margins(profiles[0]), mode, cap, err)
                self.assertEqual(
                    tuple(map(F, actual["best_guarantee"].values())),
                    (now, meter, complete_case),
                )
                status = (
                    "decisive"
                    if cap >= now
                    else "count"
                    if cap >= meter
                    else "counter_too_noisy"
                    if cap >= complete_case
                    else "cost_uncertainty"
                )
                self.assertEqual(actual["status"], status)
                if status == "count":
                    target = min((j, n) for l, j, n in all_counters if l <= cap)
                    m = actual["counter"]
                    self.assertEqual((m["worst_increments"], len(m["events"])), target)
                    true_reports = [
                        sum(row[k] for k in m["events"]) for row in profiles
                    ]
                    for q in range(max(true_reports) + err + 1):
                        keep = [
                            j for j, r in enumerate(true_reports) if abs(q - r) <= err
                        ]
                        if not keep:
                            continue
                        reading = {"count": q, "error": err, "events": m["events"]}
                        post = advise(margins(profiles[0]), mode, cap, err, reading)
                        self.assertEqual(post["status"], "decisive")

    def test_middle_choice(self):
        # A third implementation can protect against unresolved rankings.
        rows = tables(8)
        h = margins(rows[0])
        x = {s: int(s.count("1") % 2 == 0) * 10 for s in rows[0]}
        y = {s: 10 - v for s, v in x.items()}
        menu = {"s": {"x": x, "y": y, "hedge": dict.fromkeys(x, 4)}}
        self.assertEqual(advise(h, menu, 4, 0)["eligible"], ["hedge"])
        self.assertEqual(advise(h, menu, 0, 0)["status"], "count")
        # Correlated offsets must cancel within each scenario.
        other = {
            c: {k: v + 400 for k, v in row.items()} for c, row in menu["s"].items()
        }
        self.assertEqual(
            advise(h, menu, 4, 0), advise(h, menu | {"extra": other}, 4, 0)
        )

    def test_same_count_can_fail(self):
        group = tables(4)[0]
        row = {key: [1, 4] for key in group}
        d = advise(margins(group), {"s": {"l": row, "r": row}}, 2, 0)
        self.assertEqual(d["status"], "cost_uncertainty")
        self.assertEqual(d["witness_counts"][0], d["witness_counts"][1])
        self.assertEqual(d["best_guarantee"]["exact_table"], "3")
        fixed = dict.fromkeys(row, 3)
        s = {
            "fast": {"l": fixed, "r": dict.fromkeys(row, 5)},
            "slow": {"l": fixed, "r": dict.fromkeys(row, 0)},
        }
        self.assertEqual(advise(margins(group), s, 1, 0)["status"], "cost_uncertainty")

    def test_large_counts(self):
        keys = tables(1)[0]
        h = {s: 10**25 for s in margins(keys)}
        e = {k: (-1) ** k.count("1") for k in keys}
        result = advise(h, {"one": {"p": e, "q": dict.fromkeys(e, 0)}}, "1/2", 0)
        self.assertEqual(result["counter"]["separation"], 5 * 10**24 + 2)
        self.assertEqual(
            result["best_guarantee"],
            {"now": "1", "one_counter": "0", "exact_table": "0"},
        )
