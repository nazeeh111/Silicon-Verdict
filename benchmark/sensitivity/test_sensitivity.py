"""Corner, roster and sparse perturbation regression checks."""

import csv
import io
import json
import random
import unittest
from fractions import Fraction as F
from itertools import combinations, product

from . import envelope as e
from . import panel as p
from . import study, vertices


class Bounds(unittest.TestCase):
    def test_ties_scale_and_swap(self):
        for vals in ((2, 3, 4), (4, 4, 1), (4, 3, 2), (7, 9)):
            for i, j in product(range(len(vals)), repeat=2):
                a, b = e.endpoints(e.Trial(vals, i, j), 120000)
                c, d = e.endpoints(e.Trial([x * 314159 for x in vals], j, i), 120000)
                self.assertEqual((a.delta, b.delta), (-d.delta, -c.delta))
                self.assertLessEqual(a.delta, F(100 * (vals[i] - vals[j]), min(vals)))
                self.assertGreaterEqual(
                    b.delta, F(100 * (vals[i] - vals[j]), min(vals))
                )
                if i == j:
                    self.assertEqual((a.delta, b.delta), (0, 0))
        self.assertEqual(
            e.contrast({"a": e.Trial((2, 2), 0, 1)})["first_ambiguous_ppm"], 0
        )
        self.assertEqual(
            e.contrast({"b": e.Trial((1, 2_000_001), 0, 1)})["first_ambiguous_ppm"],
            None,
        )

    def test_independent_orientation_corners(self):
        for i, j in ((0, 1), (2, 1), (1, 2), (0, 0)):
            for side in [(6, 8, 7, 7, 9, 5), (9, 9, 11, 12, 7, 7), (1, 1, 1, 1, 1, 1)]:
                goal = [max(a, b) for a, b in zip(side[::2], side[1::2])]
                trial = e.Trial(goal, i, j)
                a, b = e.endpoints(trial, 200000)
                values = []
                for weights in product((4, 6), repeat=6):
                    ch = [x * y for x, y in zip(side, weights)]
                    costs = [max(ch[k : k + 2]) for k in (0, 2, 4)]
                    values.append(F(100 * (costs[i] - costs[j]), min(costs)))
                self.assertEqual((min(values), max(values)), (a.delta, b.delta))

    def test_subset_minimum(self):
        rng = random.Random(77018)
        for n in range(1, 8):
            for _ in range(20):
                panel = {
                    str(i): e.Trial([rng.randrange(1, 20) for _ in range(4)], 0, 1)
                    for i in range(n)
                }
                base = {k: e.upper(v, 0).delta for k, v in panel.items()}
                initial = sum(base.values())
                move = {
                    k: e.endpoints(v, 120000)[0 if initial > 0 else 1].delta
                    for k, v in panel.items()
                }
                result = e.movement(base, move)
                counts = [
                    len(group)
                    for k in range(n + 1)
                    for group in combinations(panel, k)
                    if initial * (initial + sum(move[t] - base[t] for t in group)) <= 0
                ]
                self.assertEqual(
                    min(counts, default=None),
                    len(result) if result is not None else None,
                )

    def test_illegal_cost_or_radius(self):
        trial = e.Trial((1, 2), 0, 1)
        for r in (-1, e.PPM, 1.0, True):
            with self.assertRaises(ValueError):
                e.endpoints(trial, r)
        for q in ((1, 0), (1, False), (1, -1), (2.0, 4)):
            with self.assertRaises(ValueError):
                e.endpoints(trial._replace(cost=q), 20)


class Records(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = json.loads((p.FIRST / "issued.json").read_bytes())["programs"]
        cls.data = (p.FIRST / "outcomes.csv").read_bytes()

    def test_lost_or_repeated(self):
        lines = self.data.splitlines(True)
        for body in (lines[:-1], lines + [lines[-1]], lines[:1] + lines[2:]):
            with self.assertRaises(ValueError):
                p.recover(b"".join(body), list(self.old), self.old)

    def test_duplicate_cost_or_ineligible_side(self):
        rows = list(csv.DictReader(io.StringIO(self.data.decode())))
        seen = set()
        for row in rows:
            identity = (row["task"], row["mapped"])
            if identity in seen:
                break
            seen.add(identity)
        self.assertIn(identity, seen)

        def mutant(**fields):
            buf = io.StringIO()
            f = csv.DictWriter(buf, fieldnames=rows[0].keys())
            f.writeheader()
            f.writerows([{**r, **fields} if r is row else r for r in rows])
            return buf.getvalue().encode()

        for variant in (
            mutant(left_issues='["miss"]'),
            mutant(left_tt="1", left="1", target=row["right"]),
            mutant(target="5"),
            mutant(mapped_fs="0"),
            mutant(rtl="0" * 64),
        ):
            with self.assertRaises(ValueError):
                p.recover(variant, list(self.old), self.old)

    def test_representative_order_and_shared_oracle(self):
        _, rows, labels, _, _ = next(study.groups())
        report, trials = p.design(rows, labels, p.PAIRS[1:])
        self.assertEqual(report["units"], {"label": 216, "rtl": 188, "mapped": 187})
        signed = trials["learned_vs_signed"]
        self.assertEqual(sum(v.x == v.y for v in signed.values()), 16)
        for i, v in signed.items():
            if v.x == v.y:
                self.assertEqual(e.endpoints(v, 999999)[1].delta, 0, i)
        label = next(iter(rows))
        copy = {k: dict(v) for k, v in rows[label].items()}
        duplicate = next(k for k in p.METHODS if k != labels[label]["mapped_fs"])
        copy[duplicate] = dict(copy[labels[label]["mapped_fs"]])
        same = p.choices(copy)
        self.assertEqual(copy[same["mapped_fs"]]["mapped"], copy[duplicate]["mapped"])

    def test_altered_witness(self):
        _, rows, labels, _, _ = next(study.groups())
        record = json.loads((p.HERE / "development.json").read_bytes())["groups"][
            "sample"
        ]["contrasts"]["learned_vs_analytic"]
        record["probes"][0]["high_masks"][0][1] = 1 << 10
        with self.assertRaises(ValueError):
            vertices.verify(rows, labels, "learned_vs_analytic", record)
        record["probes"].pop(-1)
        with self.assertRaises(ValueError):
            vertices.verify(rows, labels, "learned_vs_analytic", record)
