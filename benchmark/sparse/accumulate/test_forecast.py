"""Recompute all frozen ballots from the ten saved slack paths and rational slopes."""

import csv
import hashlib
import json
import unittest
from fractions import Fraction as Q
from itertools import combinations

from . import forecast as P
from . import frame as F


def relative(row):
    values = [20_000_000 - slack for slack, _ in row["ideal"]["setup"]]
    hold = min(v for v, _ in row["ideal"]["hold"])
    return [
        Q(max(values), 10**6),
        Q(sum(values), 10**7),
        Q(max(values) - min(values), 10**6),
        Q(hold, 10**6),
        Q(row["area_um2"]) / 1000,
        Q(row["logic"]["gates"], 100),
        Q(row["logic"]["depth"], 10),
        Q(row["logic"]["ticks"], 10),
    ]


def lookup(scores):
    winners = [j for j in scores if scores[j] == min(scores.values())]
    return sorted(winners, key=lambda j: (j.split("-")[-1] not in F.BASELINES, j))


class BeforePlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frozen = P.check()
        cls.fit = json.loads(P.FIT.read_bytes())

    def test_selected_penalty(self):
        totals = {
            k: sum(v["loss_fs"] for v in runs.values())
            for k, runs in self.fit["validation"].items()
        }
        self.assertEqual(
            totals, {k: sum(v) for k, v in self.fit["sum_by_fold"].items()}
        )
        self.assertEqual(self.fit["selected"], min(totals, key=totals.get))
        self.assertEqual(self.fit["selected"], "1/256")

    def test_choices(self):
        raw = self.frozen["screen"]
        with P.TABLE.open(newline="") as file:
            table = list(csv.DictReader(file))
        self.assertEqual(len(table), 24)
        self.assertEqual(len({r["task"] for r in table}), 24)
        for row in table:
            task = self.frozen["tasks"][row["task"]]
            aliases = task["aliases"]
            group = {j for j in aliases.values() if j}
            self.assertEqual(sorted(group), task["jobs"])
            conventional = {aliases[k] for k in F.BASELINES}
            reduced = conventional | (
                {aliases["sparse"]} if aliases["sparse"] else set()
            )
            features = {j: relative(raw[j]) for j in group}
            scores = {
                "direct": {aliases["direct"]: 0},
                "mapped": {j: v[0] for j, v in features.items()},
                "controls": {j: features[j][0] for j in conventional},
                "plus_sparse": {j: features[j][0] for j in reduced},
                "area": {j: v[4] for j, v in features.items()},
                "unit": {j: v[-1] for j, v in features.items()},
            }
            for name, penalty in (("fitted", "1/256"), ("fixed", "1/16")):
                slopes = [[Q(x) for x in r] for r in self.fit["beta"][penalty]]
                predicted = {
                    k: [
                        v[0] + sum(v[i] * slopes[i][c] for i in range(8))
                        for c in range(6)
                    ]
                    for k, v in features.items()
                }
                for j, t in predicted.items():
                    delta = [
                        round((t[c] - predicted[aliases["direct"]][c]) * 10**6)
                        for c in range(6)
                    ]
                    self.assertEqual(task["differences_from_direct_fs"][name][j], delta)
                scores[name] = {
                    k: max(
                        t[c] - other[c]
                        for other in predicted.values()
                        for c in range(6)
                    )
                    for k, t in predicted.items()
                }
            self.assertEqual(set(scores), set(task["votes"]))
            for name, values in scores.items():
                self.assertEqual(lookup(values), task["votes"][name]["ties"])
                self.assertEqual(lookup(values)[0], row[name])

    def test_disjoint_samples(self):
        for p, m in F.TASKS:
            case = F.task(p, m)
            task = self.frozen["tasks"][case]
            labels = sorted(j.split("-", 1)[1] for j in task["jobs"])
            pairs = sorted(
                combinations(labels, 2),
                key=lambda z, p=p, m=m: hashlib.sha256(
                    f"{p}|{m}|{z[0]}|{z[1]}".encode("ascii")
                ).digest(),
            )
            ref = list(map(tuple, task["samples"]["reference"]))
            stress = list(map(tuple, task["samples"]["stress"]))
            self.assertEqual(ref, pairs[:3])
            self.assertFalse(set(ref) & set(stress))
            self.assertEqual(len(stress), min(3, task["samples"]["eligible"]))
            for one, two in stress:
                a, b = [self.frozen["screen"][case + "-" + k] for k in (one, two)]
                self.assertLess(
                    (a["ideal"]["period_fs"] - b["ideal"]["period_fs"])
                    * (a["logic"]["ticks"] - b["logic"]["ticks"]),
                    0,
                )

    def test_wrong_evidence(self):
        with self.assertRaises(ValueError):
            P.review(
                self.frozen["receipt"],
                {**self.frozen["tools"], "clock": "0" * 64},
                "map",
                P.STAGE,
            )
        with self.assertRaises(ValueError):
            P.assemble(self.frozen["receipt"], self.frozen["tools"], {})


if __name__ == "__main__":
    unittest.main()
