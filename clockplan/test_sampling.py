"""Check the bound by constructing actual sample index brackets."""

import itertools
import json
import random
import unittest
from dataclasses import replace
from fractions import Fraction as Q
from math import ceil, floor
from pathlib import Path

from . import audit, examples, sheets
from .records import Grid, Protocol, first_accepted, last_accepted


def enumerate_brackets(rate, extra, separation):
    pitch = Q(1_000_000, rate)
    cuts = sorted({Q(0), pitch, -separation % pitch})
    points = [*cuts[:-1], *((a + b) / 2 for a, b in itertools.pairwise(cuts))]
    outer = []
    for phase in points:
        left = ceil(phase / pitch) - 1
        right = floor(phase / pitch) + 1
        first = ceil((phase + separation) / pitch) - 1
        last = floor((phase + separation) / pitch) + 1
        outer.append(((first - right) * pitch - extra, (last - left) * pitch + extra))
    return min(l for l, r in outer), max(r for l, r in outer)


class Sampler(unittest.TestCase):
    def test_phase_cells_and_exact_crossings(self):
        for rate in (1, 16, 19, 32, 43, 50, 80, 99, 211, 320, 1000):
            period = 1000000 // rate
            for point in (
                period - 1,
                period,
                period + 1,
                5 * period,
                5 * period + 1,
                scale(rate),
            ):
                for jitter in (0, 1, 25000):
                    p = Protocol(Grid(), delivery=jitter, rate=rate, guard=2000)
                    expected = (
                        enumerate_brackets(rate, p.guard, point - jitter)[0],
                        enumerate_brackets(rate, p.guard, point + jitter)[1],
                    )
                    (one,) = sheets.brackets(p, [point])
                    got = Q(one["minimum_fs"]), Q(one["maximum_fs"])
                    self.assertEqual(got, expected)
                    self.assertLessEqual(got[0], point - jitter)
                    self.assertGreaterEqual(got[1], point + jitter)

    def test_integer_inverse_at_ties(self):
        rng = random.Random(1622)
        for _ in range(700):
            p = Protocol(
                Grid(),
                delivery=0,
                guard=rng.choice((0, 1, 2000)),
                rate=rng.choice((1, 2, 16, 50, 77, 320, 999, 1000011)),
            )
            lo = rng.randint(-100, 50000000)
            hi = lo + rng.randint(-1000, 1000000)
            a, b = first_accepted(lo, p), last_accepted(hi, p)
            self.assertEqual(audit.interval_from_reader(lo, hi, p), (a, b))
            for x, wants in [(a, True), (a - 1, False)]:
                lower = enumerate_brackets(p.rate, p.guard, x)[0]
                self.assertEqual(lower >= lo, wants)
            for x, wants in [(b, True), (b + 1, False)]:
                upper = enumerate_brackets(p.rate, p.guard, x)[1]
                self.assertEqual(upper < hi, wants)

    def test_zero_clock_error(self):
        p = Protocol(Grid(), delivery=0, guard=0, rate=16)
        (x,) = sheets.brackets(p, [1_000_000])
        self.assertEqual((x["minimum_fs"], x["maximum_fs"]), ("875000", "1125000"))
        self.assertEqual(first_accepted(875000, p), 937501)
        self.assertEqual(last_accepted(1125000, p), 999999)
        for rate in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                replace(p, rate=rate)
        with self.assertRaises(ValueError):
            replace(p, guard=-1)
        with self.assertRaises(ValueError):
            Protocol(Grid(), guard=1)

    def test_ideal_adc_example_and_prior_replay(self):
        p = Protocol(Grid(), reversal=True, rate=16, guard=2000)
        data = examples.encode(examples.adder())
        files = sheets.files(data, p, 2)
        self.assertEqual(sheets.recover(files["plan.json"]), (p, 2))
        doc = json.loads(files["plan.json"])
        self.assertEqual(doc["fraction"], "1/4294967296")
        self.assertEqual(doc["last_delivery_fs"], 61999)
        self.assertIn(b"16 GSa/s", files["index.html"])
        self.assertIn("Ideal reader", sheets.printout(doc))
        self.assertEqual(len(doc["sample_brackets"]), 2)
        direct = replace(p, rate=None, guard=0, keep=(47901000,))
        earlier = sheets.files(data, direct, 2)
        self.assertEqual(
            (Path(__file__).resolve().parents[1] / "docs/clockplan.html").read_bytes(),
            earlier["index.html"],
        )
        self.assertNotIn("sample_brackets", json.loads(earlier["plan.json"]))
        self.assertNotIn("rate", json.loads(earlier["plan.json"])["protocol"])


def scale(rate):
    return 1_000_000 * rate
