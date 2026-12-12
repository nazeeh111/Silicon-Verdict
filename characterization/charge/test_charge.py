from decimal import Decimal as D
import unittest

from .audit import pair_check, equal
import random

from .model import u
from .state import transpose
from .run import add_bits, fj


class Checks(unittest.TestCase):
    def test_transpose(self):
        rng = random.Random(2026)
        for n, m in ((1, 1), (2, 3), (13, 7), (67, 128), (459, 97)):
            x = [rng.getrandbits(m) for _ in range(n)]
            y = transpose(x, m)
            self.assertEqual(transpose(y, n), x)
            self.assertEqual(
                y, [sum(((v >> j) & 1) << k for k, v in enumerate(x)) for j in range(m)]
            )

    def test_sign_and_limit(self):
        test = {
            "lower": "direct",
            "alternative_minus_direct_fj": [D("16"), D("8")],
            "exclusive_per_window_limit_fj": D("2"),
        }
        pair_check([D("16"), D("8")], test)
        for k, v in [
            ("lower", "alternative"),
            ("exclusive_per_window_limit_fj", D("4")),
            ("alternative_minus_direct_fj", [D("16"), D("-8")]),
        ]:
            with self.assertRaises(ValueError):
                pair_check([D("16"), D("8")], {**test, k: v})

    def test_tie(self):
        gaps = [D("0"), D("-4")]
        record = dict(
            lower="unresolved",
            alternative_minus_direct_fj=gaps,
            exclusive_per_window_limit_fj=None,
        )
        pair_check(gaps, record)
        with self.assertRaises(ValueError):
            pair_check(gaps, {**record, "exclusive_per_window_limit_fj": D("0")})

    def test_magnitude(self):
        equal(D("0.555555556"), D(5) / 9)
        with self.assertRaises(ValueError):
            equal(D("0.555555555"), D(5) / 9)

    def test_units(self):
        self.assertEqual(fj(u("1e-3")), 1.44)
        self.assertEqual(fj(u("1"), 2), 720)
        x = [0] * 4
        add_bits(x, 11, 7)
        add_bits(x, 5, 30)
        self.assertEqual(x, [37, 7, 30, 7])
        with self.assertRaises(ValueError):
            u("-1")
        with self.assertRaises(ValueError):
            u("1e-16")


if __name__ == "__main__":
    unittest.main()
