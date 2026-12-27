"""Compare analytic and cut solutions and falsify weakened claims."""

import copy
import json
import unittest
from fractions import Fraction as Q
from itertools import product

from . import check, cuts, distinct, envelope, ledger


class Penalty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = json.loads(ledger.OUT.read_bytes())

    def test_table(self):
        self.assertEqual(self.full, envelope.analyze())
        row = self.full["budget"]["6"]
        self.assertEqual(row["scenarios"]["total"], 2280863)
        self.assertEqual(row["margin"]["total"], 1875883)
        self.assertEqual(self.full["tie"], "25328/3")
        n, w = check.validate(self.full)
        self.assertGreaterEqual(n, 189)
        self.assertEqual(w, json.loads(check.WITNESS.read_bytes()))

    def test_shared(self):
        y = {"x": 10, "a": 6, "b": 4}
        # Both positive parts are active. The error on x cancels.
        p, n = [("x", "a")], [("x", "b")]
        self.assertEqual(ledger.limits(p, n, y, 1), 2)
        self.assertEqual(envelope.value(envelope.curve(p, n, y), 1), 0)
        self.assertEqual(cuts.solve(y, p, n, 1)[0], 0)
        self.assertEqual(cuts.solve({}, [], [], 5), (0, {}))

    def test_affine_intervals(self):
        # Small integer cases where all order-cell vertices are integral.
        # Test graph reuse, cancellation, parallel edges and opposing signs.
        nodes = "abc"
        for plus, minus in (
            (["ab", "ac"], ["bc"]),
            (["ab", "ab"], ["ac", "ab"]),
            (["ab", "bc", "ca"], ["ac", "bc"]),
            ([], ["ca"]),
        ):
            for center in product(range(3), repeat=3):
                y = dict(zip(nodes, center, strict=True))
                curve = envelope.curve(plus, minus, y, 2)
                cuts.prove(y, plus, minus, curve, 1)
                for r in range(3):
                    possible = product(*(range(c - r, c + r + 1) for c in center))
                    target = max(
                        cuts.gap(dict(zip(nodes, z, strict=True)), plus, minus)
                        for z in possible
                    )
                    self.assertEqual(envelope.value(curve, r), target)
        self.assertIsNone(envelope.tie([(0, -2), (1, -1)]))
        self.assertEqual(envelope.tie([(Q(0), Q(-5)), (Q(2), Q(7))]), Q(5, 6))

    def test_unsupported_chord(self):
        # Endpoints alone agree, but the chord floats above the hinge inside.
        with self.assertRaises(ValueError):
            cuts.prove({"a": 0, "b": 2}, ["ab"], [], [(Q(0), Q(0)), (Q(2), Q(2))], 1)

    def test_missing_branch_switch(self):
        # The true curve bends inside (1, 3/2), away from all half-distances.
        y = {"a": 3, "b": 0, "c": 2, "d": 1}
        p, n = ["bc", "bd"], ["ac", "cd"]
        a, b = Q(1), Q(3, 2)
        chord = [(a, Q(0)), (b, Q(1))]
        active = []
        for radius, target in chord:
            values = {s: cuts.branch(y, s, n, radius)[0] for s in cuts.points(p)}
            self.assertEqual(max(values.values()), target)
            active.append({s for s, f in values.items() if f == target})
        self.assertTrue(active[0].isdisjoint(active[1]))
        self.assertEqual(cuts.at(chord, Q(5, 4)), Q(1, 2))
        self.assertEqual(cuts.solve(y, p, n, Q(5, 4))[0], 0)
        with self.assertRaisesRegex(ValueError, "unsupported interval"):
            cuts.prove(y, p, n, [(Q(0), Q(-2)), *chord], 1)
        cuts.prove(y, p, n, [(Q(0), Q(-2)), chord[0], (Q(5, 4), Q(0)), chord[1]], 1)

    def test_tampering(self):
        for change in (
            lambda t: t.update(physical=True),
            lambda t: t["inputs"].update({"pairs.csv": "0" * 64}),
            lambda t: t.update(tie=None),
            lambda t: t.update(tie="8500"),
            lambda t: t["budget"]["2"]["scenarios"].update(maps=73),
            lambda t: t["curves"].pop("p3v0"),
            lambda t: t["by_task"].update(p0v4=0),
            lambda t: t["lower"][1].__setitem__(1, "331841"),
            lambda t: t["curves"]["p0v4"]["upper"][0].__setitem__(1, "-7634"),
        ):
            t = copy.deepcopy(self.full)
            change(t)
            with self.assertRaises(ValueError):
                check.validate(t)

    def test_distinct(self):
        info = distinct.audit()
        self.assertEqual(json.loads(distinct.OUT.read_bytes()), info)
        for policy, record in info["by_budget"]["2"].items():
            self.assertEqual([record["pairs"], record["layouts"]], [37, 148], policy)
        self.assertEqual(
            distinct.select([("x", "ab"), ("z", "cd"), ("u", "ac")], 3), ["ab", "ac"]
        )


if __name__ == "__main__":
    unittest.main()
