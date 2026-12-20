"""The reference assignments, control alternatives, cost radii and short traces."""

import itertools as it
import json
import unittest

from . import decision as d
from . import verify_choices as check


class Decisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = d.source()
        cls.file = json.loads(d.SCORES.read_bytes())
        cls.released = d.reader.ROLES[0]

    def test_boundaries(self):
        self.assertEqual(self.data, check.archives())
        self.assertEqual(len(d.alternatives("duplicated")), 2520)
        for name, row in self.file["curves"].items():
            self.assertEqual(row["zero_at"], 4 if name.startswith("released/") else 6)
            first = 6 if name in ("duplicated/issued", "duplicated/balanced") else 4
            self.assertEqual(list(set(row["individual_zero_at"].values())), [first])
            self.assertTrue(row["budgets"][row["zero_at"] - 1]["max_loss_fs"] > 0)

    def test_assignment(self):
        for n in range(4):
            self.assertEqual(
                len(d.feasible(self.released, "duplicated", d.graph((5,) * n))), 2520
            )
        for masks in ((5, 5, 5, 5), (5, 10, 6, 9)):
            self.assertEqual(
                d.feasible(self.released, "released", d.graph(masks)), (self.released,)
            )
        self.assertEqual(
            len(d.feasible(self.released, "duplicated", d.graph((2,) * 4))), 90
        )
        with self.assertRaisesRegex(ValueError, "identifiable"):
            d.ambiguity(*d.reader.ROLES, [5] * 4)
        self.assertEqual(
            len(d.feasible(self.released, "duplicated", d.graph((2, 2, 4, 4, 6, 6)))), 6
        )

    def test_real_worst_case(self):
        trials = self.file["curves"]["duplicated/any"]["budgets"]
        self.assertEqual(
            [row["max_loss_fs"] for row in trials], [879800] * 4 + [355550] * 2 + [0]
        )
        for row in trials[:6]:
            witness = row["witness"]
            key = witness["row"]
            ref, values = self.data[key]
            price = row["per_table"][key]["radius"]["25000"]
            alt = tuple(map(int, price["worst_attribution"]))
            self.assertEqual(sorted(ref), sorted(alt))
            for current, proposed, common in zip(
                ref, alt, witness["compatible_words"], strict=True
            ):
                for idx in (current, proposed):
                    self.assertLessEqual(
                        sum(
                            v != "-" and (m >> idx) & 1 != int(v)
                            for m, v in zip(row["masks"], common, strict=True)
                        ),
                        1,
                    )
                    self.assertLessEqual(common.count("-"), 1)
            at = check.METHODS.index(price["method"])
            # Enumerate all 256 vertices of the uncertainty box rather than
            # evaluating the analytic maximizer a second time.
            worst = 0
            for perturb in it.product((-25000, 25000), repeat=8):
                scenario = tuple(v + p for v, p in zip(values, perturb, strict=True))
                periods = check.group_worst(scenario, alt)
                worst = max(worst, periods[at] - min(periods))
            self.assertEqual(worst, row["max_loss_fs"])

    def test_clock_consistency(self):
        for labels, t in self.data.values():
            active = tuple(2 for _ in range(4))
            self.assertEqual(d.graph(active), d.graph(tuple(15 - w for w in active)))
            for name in d.SETS:
                untested = d.bound(labels, t, name, 0)
                tested = d.bound(labels, t, name, d.graph((3, 5, 6, 9, 10, 12)))
                self.assertEqual(tested["maps"], 1)
                self.assertEqual(tested["radius"]["25000"]["loss_fs"], 0)
                self.assertGreater(untested["radius"]["0"]["loss_fs"], 0)

    def test_corruption(self):
        with self.assertRaisesRegex(ValueError, "scope"):
            check.verify({**self.file, "physical": True})
        with self.assertRaisesRegex(ValueError, "scope"):
            check.verify({**self.file, "vectors": {}})
        for n in range(9):
            self.assertEqual(
                (not check.damaged((0,) * n).isdisjoint(check.damaged((1,) * n))), n < 4
            )


if __name__ == "__main__":
    unittest.main()
