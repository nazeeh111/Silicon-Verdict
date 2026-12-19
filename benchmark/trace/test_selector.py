"""Numerical controls for the fixed prospective choice and transfer partitions."""

import unittest
from copy import deepcopy
from fractions import Fraction as F

from . import issue
from . import selector as s


def row(a=100, t=10, depth=3, ticks=2, f=50, ca=100, ct=10):
    return {
        "source": "example",
        "ideal": {
            "area_nm2": a,
            "ideal": {"tt": {"period_fs": t - 2}, "ss": {"period_fs": t}},
            "depth": depth,
            "simulation": {"ticks": ticks},
        },
        "fpga": {"seeds_khz_lc": {"11": [f + 1, 40], "29": [f - 1, 42], "47": [f, 39]}},
        "layouts": {
            "left": {"area_nm2": ca, "timing": {"ff": {"period_fs": ct}}},
            "right": {"area_nm2": ca + 2, "timing": {"ss": {"period_fs": ct - 1}}},
        },
    }


def fixture(board):
    # Invented development controls stay in memory. No records or scores are published.
    sample = {}
    for k, g in board["tasks"].items():
        prior = g["population"] == "prior"
        cases = {}
        for m in s.members(g):
            ref = row()
            ref["source"] = g["decisions"][m]["task"]["sha256"]
            if not prior:
                ref.pop("layouts")
            cases[m] = ref
        sample[k] = {"case": k, "phase": "prior" if prior else "new", "results": cases}
    return sample


class Selector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = issue.read()

    def test_measurement(self):
        r = row()
        self.assertEqual(s.cost(r), 1000)
        self.assertEqual(s.pre(r)["inverse_fpga"], F(1, 50))
        self.assertEqual(s.pre(r)["product"], 1000)
        self.assertEqual(s.point(r, r), ((0, 0, 0, 0), 1))
        self.assertEqual(s.fixed(F(7, 2000000)), F(4, 10**6))
        self.assertEqual(s.fixed(-F(5, 2000000)), F(-2, 10**6))
        other = row(110, 12, 6, 3, 40, 90, 12)
        self.assertEqual(
            s.point(other, r), ((F(1, 10), F(1, 5), 1, F(1, 4)), F(33, 25))
        )
        self.assertEqual(
            list(s.observations({"default": r, "ks": other}))[1][1], F(-6, 25)
        )
        self.assertEqual(s.regret({"default": r, "ks": other}, "ks"), F(2, 25))
        del r["layouts"]["left"]
        with self.assertRaises(ValueError):
            s.cost(r)

    def test_hand_solution(self):
        # Task A has points (x,y)=(0,0),(1,-1) and task B just (0,0).
        # Thus J(beta)=(beta+1)^2/4 + lambda*beta^2, derivative vanishes
        # at -1/(1+4*lambda). Pooled per-design weighting would differ.
        a = {"default": row(), "neural": row(a=200)}
        b = {"default": row()}
        m = {"A": s.moments(a), "B": s.moments(b)}
        for penalty in s.PENALTIES[1:]:
            w = s.fit(m, penalty)
            self.assertEqual(w, (-F(1) / (1 + 4 * F(penalty)), 0, 0, 0))
        self.assertEqual(s.fit(m, "infinite"), (0, 0, 0, 0))
        self.assertEqual(
            s.solve(
                [[0, 1, 0, 0, 2], [1, 0, 0, 0, 1], [0, 0, 1, 0, 3], [0, 0, 0, 1, 4]]
            ),
            (1, 2, 3, 4),
        )
        with self.assertRaises(ValueError):
            s.solve([[0] * 5] * 4)

    def test_pair_census(self):
        baseline = row()
        pairs = {
            "ks": row(t=8, depth=4, ticks=3, f=100),
            "default": baseline,
            "neural": deepcopy(baseline),
        }
        z = s.disagreements(pairs)
        self.assertEqual((z["total"], z["count"]), (3, 2))
        self.assertEqual(
            z["pairwise"]["depth/period"], {"opposite": 2, "ties": 1, "agree": 0}
        )
        self.assertEqual(s.ordered(pairs), ["default", "neural", "ks"])
        self.assertEqual(
            s.ranking({"neural": 0, "default": 0}, ["default", "neural"])[0], "default"
        )

    def test_partition(self):
        work = fixture(self.board)
        q = s.freeze(self.board, work)
        self.assertEqual(q["model"]["penalty"], "infinite")
        self.assertEqual(len(q["model"]["folds"]), 8)
        self.assertEqual(len(q["model"]["folds"]["32"]["test"]), 4)
        self.assertEqual(len(q["model"]["folds"]["64"]["test"]), 4)
        for w, fold in q["model"]["folds"].items():
            for key in fold["train"]:
                self.assertNotEqual(self.board["tasks"][key]["width"], int(w))
        self.assertEqual(len(q["tasks"]), 24)
        arms = {k: i["arm"] for k, i in q["tasks"].items()}
        for op, widths in issue.LEVELS.items():
            ordered = [
                issue.key(n, op)
                for n in sorted(widths, key=lambda n: issue.label(n, op))
            ]
            self.assertEqual(
                [arms[k] for k in ordered],
                ["reference", "reference", "stress", "remainder"],
            )
        for item in q["tasks"].values():
            c = item["choices"]
            self.assertEqual(len(c), 19)
            self.assertEqual(c["fitted"], "default")
            self.assertEqual(c["logic_depth"], "default")
        leaked = work["add-17"]["results"]["default"]
        leaked["layouts"] = {}
        with self.assertRaisesRegex(ValueError, "premature"):
            s.freeze(self.board, work)
        del leaked["layouts"]
        del work["cin-64"]["results"]["default"]
        with self.assertRaisesRegex(ValueError, "source alignment"):
            s.freeze(self.board, work)
