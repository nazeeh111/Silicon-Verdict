"""The clock comparison has open margins, the digitizer a closed acceptance band."""

import argparse
import json
import tempfile
import unittest
from fractions import Fraction
from itertools import product
from pathlib import Path

from bench.trace import pair

from . import check, screen, traces
from .__main__ import exact, plan
from .bounds import PS, UNIT, Limits, Reader, enumerate_spans, witness


class Sampling(unittest.TestCase):
    def test_equality(self):
        clock = Limits(998 * PS, 1010 * PS, 100 * PS, 1000 * PS)
        self.assertEqual(clock.candidates(2 * PS, 0), [])
        self.assertEqual(clock.candidates(5 * PS, PS), [1004 * PS])
        self.assertFalse(clock.candidates(6 * PS, PS))
        self.assertEqual(clock.best(PS), 1004 * PS)
        nominal = Reader(100000, jitter=0, u=0)
        self.assertEqual(nominal.spans(1000 * PS), (100, 100))
        self.assertTrue(nominal.fits(1000 * PS, 10 * PS))
        self.assertFalse(nominal.fits(1000 * PS, 10 * PS - 1))
        for gap in (99, 101):
            with self.assertRaises(ValueError):
                witness(nominal, gap, 1000 * PS)

    def test_attainable(self):
        for rate, a, b, jitter, offset in product(
            (16000, 62500, 109000, 179000, 400000),
            (1, 2),
            (1, 2),
            (0, 1, 2 * PS),
            (-1, 0, 1),
        ):
            r = Reader(rate, a, b, jitter, 3 * PS)
            p = 1084 * PS + offset
            start, end = r.spans(p)
            self.assertEqual(list(range(start, end + 1)), enumerate_spans(r, p))
            for k in range(start, end + 1):
                u, v = witness(r, k, p)
                self.assertLessEqual(abs((v - u) - p), jitter)
                lo, hi = r.bracket(k)
                self.assertTrue(lo < (v - u) * r.rate < hi)
            self.assertLessEqual(
                r.ps(p),
                Fraction(jitter + r.u, PS) + Fraction((a + b) * UNIT, r.rate * PS),
            )

    def test_receiver(self):
        r = Reader(16000, jitter=0, u=0)
        self.assertEqual(r.ps(1000 * PS), Fraction(125, 2))
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "clock.csv"
            state, _ = traces.exercise(file, r, 16, 1000 * PS, 25 * PS)
            self.assertEqual(state, "outside_refused")
            state, _ = traces.exercise(file, r, 16, 1000 * PS, 125 * PS // 2)
            self.assertEqual(state, "equality_pass")
            data = file.read_text()
            file.write_text(
                data.replace(
                    "0.000000000,0\n62.500000000,1000\n",
                    "0.000000000,500\n62.500000000,500\n",
                )
            )
            self.assertNotEqual(data, file.read_text())
            with self.assertRaisesRegex(ValueError, "ambiguous threshold"):
                pair(file, traces.settings(r, 125 * PS // 2), 1000)

    def test_capacity(self):
        joint = screen.limits()["both"]
        self.assertEqual(min(v.capacity(v.original) for v in joint.values()), 30938)
        self.assertEqual(min(v.capacity(v.best(PS)) for v in joint.values()), 34938)
        self.assertEqual(min((v.stop - v.start) // 2 for v in joint.values()), 35773)
        ff = joint["stored/ff"]
        self.assertEqual(ff.candidates(17 * PS, PS), [1086 * PS, 1087 * PS])
        self.assertEqual(ff.candidates(34938, PS), [])
        self.assertEqual(len(ff.candidates(34937, PS)), 1)

    def test_nonmonotone(self):
        for rate, n in [(109, 6), (112, None), (125, 6)]:
            out = plan(Reader(rate * 1000), 17 * PS, True)
            if n is None:
                self.assertLess(out["matched_of_six"], 6)
            else:
                self.assertEqual(out["matched_of_six"], n)
                self.assertFalse(out["approved"] or out["physical"])
                self.assertEqual(out["decision"], "HOLD")
        fixed = plan(Reader(500000), 25 * PS, False)
        self.assertEqual(fixed["matched_of_six"], 4)
        self.assertEqual(fixed["cases"]["stored/ff"]["status"], "unavailable")
        self.assertEqual(plan(Reader(500000), 25 * PS, True)["matched_of_six"], 5)

    def test_symmetric_single(self):
        for v in (1, 2):
            q = plan(Reader(200000, v, 3 - v), 17 * PS, True)
            self.assertEqual(q["matched_of_six"], 6)
        self.assertEqual(plan(Reader(200000, 2, 2), 17 * PS, True)["matched_of_six"], 0)

    def test_rate_mutation(self):
        obj = json.loads(screen.OUTPUT.read_bytes())
        obj["scenarios"]["original25"]["reader"]["clear"]["counts_from_one_gsa"][0] += 1
        with self.assertRaisesRegex(ValueError, "rate census"):
            check.verify(obj)

    def test_invalid(self):
        for text in ("inf", "-1", "nan", "1.00001", "1e6", "1 2"):
            with self.assertRaises(argparse.ArgumentTypeError):
                exact(text, PS)
        self.assertEqual(exact("109.001", 1000), 109001)
        for args in [
            (True,),
            (0,),
            (-2,),
            (16000, 1, True),
            (16000, 3),
            (16000, 1, 2, 0, -1),
        ]:
            with self.assertRaises(ValueError):
                Reader(*args)
        with self.assertRaises(ValueError):
            plan(Reader(16000, u=0), 25 * PS, True)
        with self.assertRaises(ValueError):
            Reader(16000).guaranteed_msa(5 * PS)


if __name__ == "__main__":
    unittest.main()
