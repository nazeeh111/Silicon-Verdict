"""Adversarial comparisons, including ties, dependencies and missing cells."""

import copy
import unittest
from fractions import Fraction as F
from itertools import product

from . import check, robust, study


class Choices(unittest.TestCase):
    def test_small(self):
        count = 0
        for v in product(range(3), repeat=6):
            table = {
                "a": dict(zip("xyz", v[:3], strict=True)),
                "b": dict(zip("xyz", v[3:], strict=True)),
            }
            scores = check.regret(table)
            if sum(x == min(scores.values()) for x in scores.values()) > 1:
                with self.assertRaisesRegex(ValueError, "unique"):
                    robust.stability(table)
                continue
            count += 1
            quad = {k: {m: 4 * q for m, q in row.items()} for k, row in table.items()}
            first = min(scores, key=scores.get)
            for rival in sorted(set("xyz") - {first}):
                for fun, model in ((robust.challenge, False), (robust.shared, True)):
                    q = fun(table, first, rival)[0]
                    self.assertGreater(q, 0)
                    self.assertEqual((4 * q).denominator, 1)
                    self.assertTrue(check.compare(quad, first, rival, 4 * q, model))
                    self.assertFalse(
                        check.compare(quad, first, rival, 4 * q - 1, model)
                    )
        self.assertGreater(count, 200)

    def test_model_identity(self):
        d = study.inputs()
        a, q, answers = robust.stability(d)
        self.assertEqual((a, q), ("signed", F("79440.5")))
        self.assertEqual(answers["direct"][1], "exchange4/tt")
        shared = {k: robust.shared(d, a, k)[0] for k in answers}
        self.assertEqual(min(shared, key=shared.get), "binary")
        self.assertEqual(min(shared.values()), F("90071.25"))
        for perturbed in (False, True):
            g = F("65449.5") + F(int(perturbed), 4)
            options = robust.shortlists(d, 2, g)
            self.assertEqual(options["binary", "signed"], F(int(perturbed), 2))

    def test_invariant(self):
        d = study.inputs()
        shifted = {
            s: {m: v + 3100 * j for m, v in row.items()}
            for j, (s, row) in enumerate(d.items())
        }
        self.assertEqual(robust.worst(d), robust.worst(shifted))
        for rival in ("direct", "binary", "skew"):
            for rule in (robust.challenge, robust.shared):
                self.assertEqual(
                    rule(d, "signed", rival)[0], rule(shifted, "signed", rival)[0]
                )

    def test_whole_percentage(self):
        panel = {"x": {"a": 4, "b": 5}, "y": {"a": 3, "b": 3}}
        check.percent(panel, "a", "0")
        check.percent(panel, "b", "25")
        check.percent(panel, "b", "100/4")
        for invalid in (
            "0",
            "1/0",
            "24",
            "25/1/1",
            "25.0",
            "250000000000000000001/10000000000000000000",
        ):
            with self.assertRaises(ValueError):
                check.percent(panel, "b", invalid)

    def test_mutation(self):
        packet, rows = check.read()
        for n in range(9):
            damaged = copy.deepcopy(packet["full"])
            v = damaged["challenges"]["direct"]
            if n == 0:
                v["radius_quarter_fs"] -= 1
            if n == 1:
                v["shared"]["radius_quarter_fs"] += 1
            if n == 2:
                v["table_quarter_fs"]["exchange4/tt"]["signed"] += 1
            if n == 3:
                del damaged["menus"][1]
            if n == 4:
                damaged["relative_pct"]["direct"] = "0"
            if n == 5:
                v["shared"]["bias_quarter_fs"]["binary"] *= 2
            if n == 6:
                v["active"] = "four/tt"
            if n == 7:
                v["all_bounds_quarter_fs"]["exchange4/ss"] -= 1
            if n == 8:
                v["shared"]["comparator"] = "signed"
            with self.subTest(n=n), self.assertRaises(ValueError):
                check.verify(rows, damaged)

    def test_bad_framing(self):
        for x in [False, 1.25, -1, float("nan"), None]:
            with self.assertRaises(ValueError):
                robust.stability({"a": {"m": 1, "n": 2}, "b": {"m": x, "n": 1}})
        for q in [0, 5, True, F(1, 3)]:
            with self.assertRaises(ValueError):
                robust.shortlists(study.inputs(), q)
        with self.assertRaises(ValueError):
            robust.challenge(study.inputs(), "direct", "direct")


if __name__ == "__main__":
    unittest.main()
