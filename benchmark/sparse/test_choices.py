"""Independent ordering checks for the declared choices and pair samples."""

import hashlib
import unittest
from decimal import Decimal, localcontext
from itertools import combinations, product

from . import choices, lock, population
from .program import CONTROLS, MODES


class Forecast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = choices.read()

    def test_one_choice_per_task(self):
        for role, table in self.book["cohorts"].items():
            self.assertEqual(len(table), 32)
            available = population.candidates(role)
            for p, m in product(range(4), range(8)):
                task = table[f"p{p}m{m}"]
                labels = {k: available[lock.label(p, m, k)] for k in lock.METHODS}
                scores = {
                    k: self.book["screen"][v["job"]] for k, v in labels.items() if v
                }
                for strategy, ballot in task["ballots"].items():
                    keys = [
                        k
                        for k in scores
                        if strategy in ("unit", "ideal")
                        or k in CONTROLS
                        or k == strategy
                    ]
                    levels = {
                        k: (
                            scores[k]["logic"]["ticks"]
                            if strategy == "unit"
                            else scores[k]["ideal"]["period_fs"]
                        )
                        for k in keys
                    }
                    minima = {k for k in keys if levels[k] == min(levels.values())}
                    priority = minima & set(CONTROLS)
                    self.assertEqual(ballot["chosen"], min(priority or minima))
                    self.assertEqual(set(ballot["ties"]), minima)
                    self.assertEqual(ballot["score"], min(levels.values()))

    def test_control_preference(self):
        scores = {name: {"period_fs": 41, "ticks": 8} for name in (*CONTROLS, *MODES)}
        counts = choices.ballots(scores)
        self.assertTrue(all(result["chosen"] == "direct" for result in counts.values()))
        self.assertEqual(
            choices.ballots({k: scores[k] for k in CONTROLS})["sparse"]["chosen"],
            "direct",
        )

    def test_stress_and_draw(self):
        for table in self.book["cohorts"].values():
            total = 0
            for p, m in product(range(4), range(8)):
                task = table[f"p{p}m{m}"]
                values = {
                    k: self.book["screen"][v] for k, v in task["available"].items()
                }
                sample = task["samples"]
                ranking = {}
                for a, b in combinations(sorted(values), 2):
                    seed = f"{p}|{m}|{a}|{b}".encode()
                    ranking[hashlib.sha256(seed).hexdigest()] = (a, b)
                ordered = [ranking[k] for k in sorted(ranking)]
                total += len(ordered)
                self.assertEqual(sample["reference"], list(map(list, ordered[:3])))
                eligible = []
                for a, b in ordered[3:]:
                    x, y = values[a], values[b]
                    u, v = x["logic"]["ticks"], y["logic"]["ticks"]
                    r, s = x["ideal"]["period_fs"], y["ideal"]["period_fs"]
                    if (u < v and r > s) or (v < u and s > r):
                        with localcontext() as ctx:
                            ctx.prec = 60
                            size = (
                                Decimal(max(u * s, v * r)) / Decimal(min(u * s, v * r))
                            ).ln()
                        eligible.append((size, [a, b]))
                eligible.sort(key=lambda r: r[0], reverse=True)
                self.assertEqual(sample["eligible"], len(eligible))
                self.assertEqual(
                    sample["stress"], [pair for weight, pair in eligible[:3]]
                )
            self.assertEqual(total, 752)
