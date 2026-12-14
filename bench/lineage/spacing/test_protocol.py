"""Check each policy, solver run and clock independently of electrical outcomes."""

import unittest
from decimal import Decimal
from fractions import Fraction as F

from characterization.transient.cone import drive
from scripts.archive_run import LIMIT, archive_limit

from ..aperture import decks, prime, simulate
from ..capture import feedback, run
from . import protocol as p


class Timing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = p.fixed()

    def test_distinct_inputs(self):
        records = self.lock["decks"]
        self.assertEqual(len(records), 48)
        self.assertEqual(len({r["deck"] for r in records.values()}), 48)
        require = 2 * LIMIT
        key = "audit-transient-spacing-" + "5" * 40
        self.assertEqual(archive_limit(key), require)
        self.assertEqual(archive_limit(key + "a"), LIMIT)
        self.assertEqual(archive_limit(key.replace("spacing", "change")), LIMIT)

    def test_all_settings(self):
        factors = feedback.read()["scales"]
        for label, case in self.lock["cases"].items():
            for target in p.capture.labels(case)[0]:
                for final in (False, True):
                    want = case["new" if final else "old"]
                    self.assertEqual(
                        run.expected(target, p.STIMULI[label], final), want
                    )
            for corner, view in case["corner"].items():
                start = view["window"]["lower_fs"]
                stop = view["window"]["upper_fs"]
                mid = F(start + stop, 2)
                for mode, report in view["conditions"].items():
                    tick = self.lock["decks"][f"{label}/{corner}/{mode}"]
                    ps = Decimal(tick["period_ps"])
                    self.assertEqual(ps, Decimal(report["period_ps"]))
                    want = {
                        "wide": 8_000_000,
                        "initial": 8_000_000,
                        "midpoint": mid,
                        "scale": round(F(*factors[corner]) * mid),
                        "subtract": mid - 250_000,
                    }[mode.removesuffix("-fine")]
                    self.assertEqual(ps * 1000, want)
                    inside = start < want < stop
                    self.assertEqual(not report["failed"], inside)
                    self.assertEqual(mode.startswith("midpoint"), inside)
                    self.assertEqual(
                        sorted(report["failed"]),
                        sorted(
                            k for k, v in report["slack_twice_fs"].items() if v <= 0
                        ),
                    )
                    pins, _ = simulate.command(case, float(ps))
                    raw = drive(0, "clk", "clk", pins["clk"], "1.20", 50)
                    probe = type("W", (), {"bindings": {"clk": "clk"}})
                    pairs = decks.ports(prime.retime(raw), probe)["clk"]
                    prime.shape(pairs, ps, False)
                    with self.assertRaises(ValueError):
                        prime.shape(pairs, ps + Decimal("0.0005"), False)

    def test_fences(self):
        declarations = self.lock["cases"]["stored"]["corner"]["ff"]["conditions"]
        self.assertEqual(declarations["subtract"]["period_ps"], "834")
        for kind in ("sta", "sdf"):
            self.assertIn(kind + "_new_control", declarations["subtract"]["failed"])
        # Exactly zero margin or hold never passes.
        trial = [[1_100_000, 1_200_000]] * 2 + [[800_000, 975_000]] * 3
        obs = p.margins(F(1_000_000), 975_000, 25_000, trial, trial)
        self.assertEqual(len(obs["failed"]), 8)
        self.assertIn("duty", obs["failed"])
        for twice, want in ((6, 2), (10, 2), (14, 4)):
            self.assertEqual(p.period("scale", twice, F(1, 2)), want)
        with self.assertRaises(ValueError):
            p.period("new", 2_500_000, F(9, 10))
