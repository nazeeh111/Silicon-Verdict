"""Offline synthetic controls. Never open a new measurement or write a prediction."""

import copy
import json
import unittest
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from . import data as d
from . import policy as p
from . import score as s


def fake(phase, *, missing=False):
    rows = [d.HEADER]
    for k, keys in d.requests(phase).items():
        for j, (v, x, y) in enumerate(keys):
            f = 5000 + v + 5 * k - x + y
            i = -(100 + abs(x) + y + (k + v + y) % 13)
            if k == 3 or (missing and k == 10 and j == 0):
                rows.append([k, v, x, y, "", "", "flagged"])
            else:
                rows.append([k, v, x, y, f, i, "ok"])
    return d.encode(rows)


class Reader(unittest.TestCase):
    def test_allocation(self):
        self.assertEqual(len(d.ANCHORS), 27)
        self.assertEqual(d.ANCHORS[13], (80, -98, 98))
        self.assertEqual(len(d.targets()), 204)
        self.assertEqual(
            {k: len(v) for k, v in d.requests("fit").items()},
            {k: 231 if k < 6 else 27 for k in range(1, 11)},
        )
        self.assertEqual(len(set(d.OPTIONS)), 2600)
        self.assertTrue(all(13 in q and len(set(q)) == 4 for q in d.OPTIONS))
        self.assertEqual(d.targets()[0], (72, -192, 123))
        self.assertEqual(d.targets()[-1], (88, -45, 103))
        for k, keys in d.requests("assessment").items():
            self.assertFalse(set(d.requests("fit")[k]).intersection(keys))

    def test_no_imputations(self):
        with TemporaryDirectory() as tmp:
            entry = Path(tmp) / "points"
            start = "id,vdd,vbbn,vbbp,frequency,vdd_current,jitter,status\n"

            def sample(rows):
                entry.write_text(start + rows)
                return d.sample(entry, [(80, 0, 0), (80, -100, 100)])[1]

            z = "i,0.80,0,0,1.90,-.5,0,[]\n"
            good = sample(z)
            self.assertEqual(good[80, 0, 0], ("1.90", "-0.5", "ok"))
            self.assertEqual(good[80, -100, 100], ("", "", "absent"))
            for bad in ("0", "nan", "1e9999", "", "secret"):
                self.assertEqual(
                    sample(z.replace("-.5", bad))[80, 0, 0], ("", "", "invalid")
                )
            self.assertEqual(
                sample(z.replace("[]", "other"))[80, 0, 0], ("", "", "flagged")
            )
            for bad in (
                z + z,
                z.replace("0.80", "0.801"),
                z.replace("0.80", "1.80"),
                "x\n",
            ):
                with self.assertRaises(ValueError):
                    sample(bad)
            self.assertEqual(good, sample(z + "ignored,.73,-1,0,do_not_parse,NA,K,X\n"))

    def test_response_leakage(self):
        source = fake("fit")
        for bad in (
            source[:-40],
            source + source.splitlines(keepends=True)[1],
            fake("assessment"),
        ):
            with self.assertRaises(ValueError):
                d.read(bad, "fit")
        data = d.read(source, "fit")
        self.assertFalse(d.complete(data[3]))
        self.assertEqual(d.signs(data[1]), [-1])
        data[6][d.targets()[0]] = (F(1), F(1))
        with self.assertRaisesRegex(ValueError, "calibration"):
            p.predict({}, {k: data[k] for k in d.HELD})


class Rules(unittest.TestCase):
    def test_pair_direction_ties_and_spread(self):
        pair = (F(2), F(-8))
        self.assertEqual(d.cost(pair), 2)
        self.assertEqual(d.cost(pair, 1), 4)
        self.assertEqual(p.units(F(1, 2 * p.UNIT)), 1)
        self.assertEqual(p.units(F(1, 2 * p.UNIT + 1)), 0)
        values = {
            6: {d.ANCHORS[i]: pair for i in (0, 5)},
            7: {d.ANCHORS[0]: (F(1), F(-1)), d.ANCHORS[5]: (F(1), F(-4))},
        }
        g = [1] * 27
        self.assertEqual(p.choose("Fit", (5, 0), g, 6, 7, values), F(1, 3))
        self.assertEqual(p.choose("Speed", (5, 0), g, 6, 7, values), F(-1, 3))
        self.assertEqual(p.choose("Interpolate", (0, 5), g, 6, 7, values), 0)
        self.assertEqual(p.outcome(F(3), F(2), True), F(1, 2))
        self.assertEqual(p.outcome(F(3), F(2), False), 0)

    def test_rounding(self):
        for numerator in range(-6, 7):
            xs = [F(numerator, 3), F(1, 37), F(1, 10**17)]
            lo, hi = s.interval(xs)
            true = 10**15 * sum(xs) / 3
            self.assertLessEqual(lo, true)
            self.assertLessEqual(true, hi)
            self.assertLessEqual(hi - lo, 2)
        self.assertIsNone(s.interval([]))

    def test_common_truth(self):
        for ratio in (F(1), F(1001, 1000), F(4, 5), F(2)):
            left, right = (F(1), ratio), (F(1), F(1))
            for u, v in product(("L", "=", "R"), repeat=2):
                r = s.difference([(left, right, {"Decision": u, "Fit": v})])
                lo, hi = r["perturbed_outer"]
                for a, b, c, e in product((199, 201), repeat=4):
                    x = ratio * a / b**2
                    y = F(c, e**2)
                    delta = p.outcome(x, y, u != "R") - p.outcome(x, y, v != "R")
                    self.assertLessEqual(lo, delta * 10**15)
                    self.assertLessEqual(delta * 10**15, hi)
                if (u == "R") == (v == "R"):
                    self.assertEqual((lo, hi), (0, 0))

    def test_all_sets_and_mask(self):
        fit = fake("fit")
        forecast = p.issue(fit)
        issue = json.loads(forecast["issue.json"])
        self.assertEqual(issue["complete_development"], [1, 2, 4, 5])
        self.assertEqual(len(forecast["objectives.csv"].splitlines()), 2601)
        self.assertEqual(len(forecast["choices.csv"].splitlines()), 2041)
        summary = json.loads(s.score(fit, forecast, fake("assessment"))["results.json"])
        self.assertEqual(summary["paired"], 2040)
        self.assertFalse(summary["project_hardware"])
        self.assertFalse(summary["fabrication_approval"])
        self.assertEqual(summary["delete_device"][str(6)]["n"], 1224)
        self.assertIsNotNone(summary["retrospective"])
        partial = json.loads(
            s.score(fit, forecast, fake("assessment", missing=True))["results.json"]
        )
        self.assertEqual(partial["paired"], 2036)
        self.assertEqual(partial["primary"], "withheld")
        self.assertIsNone(partial["retrospective"])
        bad = copy.deepcopy(forecast)
        bad["choices.csv"] += b"\n"
        with self.assertRaisesRegex(ValueError, "wrong forecast"):
            s.score(fit, bad, fake("assessment"))
        with self.assertRaisesRegex(ValueError, "fewer than"):
            p.optimize({k: {d.ANCHORS[0]: None} for k in d.DONORS})


if __name__ == "__main__":
    unittest.main()
