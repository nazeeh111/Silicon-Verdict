"""Small exact coupled systems and faults against the actual published cases."""

import itertools
import json
import unittest
from fractions import Fraction as F
from pathlib import Path
from tempfile import TemporaryDirectory

from . import decision as q
from . import gradients, reader
from .screen import HERE, PPM, Bounds


def island(c, x):
    """Three edges meeting at one free node. Last terminal is ground."""
    v = F(sum(p * w for p, w in zip(x, c, strict=True)), sum(c))
    return tuple(w * (p - v) ** 2 for p, w in zip(x, c, strict=True))


def coarse(row):
    w, e, s = (
        sum(z) for z in zip(*((a, c, abs(a - c)) for a, _, c, _ in row), strict=True)
    )
    return Bounds(w, w, e, e, s, s, w, e)


class Fixture(unittest.TestCase):
    def test_shared_command(self):
        # Opposite gradients can cancel completely in the sum. Giving each
        # launch its own adverse direction changes the feasible set.
        a = [[2, 2, 5, 5], [3, 3, 1, 1]]
        b = [[4, 4, 1, 1], [1, 1, 3, 3]]
        total = coarse(a).add(coarse(b), 1)
        lo, hi, signs = q.support(total, a, b, 1, 0)
        self.assertEqual((lo, hi, list(signs)), (0, 0, [0, 0]))
        self.assertEqual(total.norm1, 10)
        self.assertLess(hi, PPM * total.norm1)

    def test_unchanged(self):
        # No retained edges. All weights match, but v may be different.
        unit = Bounds(7, 7, 7, 7, 0, 0, 0, 0)
        lo, hi, signs = q.support(unit, [], [], 0, 75)
        self.assertEqual((lo, hi, signs), (14 * 75, 14 * 75, b""))
        a, b, _ = q.bracket(unit, [], unit, [], 0, 10000, 75)
        self.assertEqual(a, b)
        self.assertEqual(F(a, PPM**2 * (PPM - 10000)), -F(14 * 75, PPM) * F(101, 100))

    def test_star(self):
        p = (4, 3, 3)
        z = (6, 2, 2)
        xs = ((1, 0, 0), (0, 1, 0), (1, -1, 0))

        def terms(x):
            a, b = island(p, x), island(z, x)
            self.assertTrue(all((v * 100).denominator == 1 for v in a + b))
            return [
                [int(100 * r), int(100 * r), int(100 * t), int(100 * t)]
                for r, t in zip(a, b, strict=True)
            ]

        u = [
            list(map(sum, zip(*t, strict=True)))
            for t in zip(*map(terms, xs), strict=True)
        ]
        r = 10000
        d = 25
        for k in (0, 1, 5):
            extra = terms(xs[0])
            lower, upper, witness = q.bracket(
                coarse(u), u, coarse(extra), extra, k, r, d
            )
            scale = PPM * PPM * (PPM - r)

            def exact(direction, k=k):
                def energy(c):
                    w = [n * (PPM + r * j) for n, j in zip(c, direction, strict=True)]
                    return sum(sum(island(w, x)) for x in xs + (xs[0],) * k)

                return 100 * F((PPM - d) * energy(z) - (PPM + d) * energy(p), PPM**2)

            choices = list(itertools.product((-1, 0, 1), repeat=3))
            self.assertLessEqual(F(lower, scale), min(map(exact, choices)))
            move = (
                (0, 0, 0) if witness is None else tuple((0, 1, -1)[i] for i in witness)
            )
            self.assertLessEqual(exact(move), F(upper, scale))

    def test_signed_moments(self):
        data = [(5, 9), (9, 6)]
        f = gradients.moments(data, None)
        for i, j in itertools.product(range(2), repeat=2):
            expected = sum(gradients.moments(data, w)(i, j) for w in range(4))
            self.assertEqual(f(i, j), expected)

    def test_tie_and_failures(self):
        self.assertEqual(q.first(lambda t: t > 13, 64), 14)
        self.assertEqual(q.first(lambda t: t >= 13, 64), 13)
        self.assertEqual(q.first(lambda t: t > 64, 64), 65)
        self.assertEqual(q.first(lambda t: t >= 0, 42), 0)
        a = Bounds(6, 6, 3, 3, 3, 3, 0, 0)
        self.assertRaises(ValueError, a.add, a, -1)
        self.assertRaises(ValueError, q.check_rows, a, [[6, 6, 4, 4]])
        self.assertRaises(ValueError, q.bracket, a, [], a, [], 1, PPM, 0)


class Recorded(unittest.TestCase):
    def test_false_choice(self):
        doc, lines, total, rows = reader.inputs("mixed", HERE)
        row = doc["conditions"][0]
        reader.confirm(row, lines, total, rows)
        # The nominal reversing word gives a feasible strict witness.
        for bad in (
            {"repeated_word": 0},
            {"strict_through": row["reversed_at"]},
            {"open_integers": 1},
            {"reversed_upper": 0},
            {"retained": []},
        ):
            with self.assertRaises(ValueError):
                reader.confirm({**row, **bad}, lines, total, rows)

    def test_receipt(self):
        with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            tmp = Path(folder)
            body = (HERE / "swapped-edges.json.gz").read_bytes()
            (tmp / "swapped-edges.json.gz").write_bytes(body)
            row = json.loads((HERE / "swapped.json").read_bytes())
            for bad in (
                {"states_sha256": "a" * 64},
                {"physical": True},
                {"approved": True},
                {"endpoints_sha256": "f" * 64},
                {"freeze": "0" * 40},
            ):
                (tmp / "swapped.json").write_text(json.dumps({**row, **bad}))
                with self.assertRaises(ValueError):
                    reader.inputs("swapped", tmp)


if __name__ == "__main__":
    unittest.main()
