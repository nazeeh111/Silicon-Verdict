"""Unit controls for evidence identity, perturbations and missing eligibility."""

import itertools
import unittest
from fractions import Fraction as Q

from . import evidence, forecast
from . import fixed as f
from . import verdict as v


def mock(setup=5, hold=8):
    return {
        "setup_slack_fs": [setup] * 8,
        "hold_slack_fs": [hold] * 8,
        "period_fs": 20_000_000 - setup,
        "hold_fs": hold,
        "limit_violations": 0,
        "signal_annotation": True,
        "missing_checks": False,
    }


def fixture():
    return {
        "antenna": 0,
        "drc": 0,
        "connectivity": {
            "different_pins": {},
            "sta_exceptions": {},
            "disconnected": [],
        },
        "views": {c: mock() for c in v.VIEWS},
    }


class TestVerdict(unittest.TestCase):
    def test_joint_bound(self):
        for base in itertools.product((4, 5, 8), repeat=3):
            scores = dict(zip(("p", "q", "z"), base, strict=True))
            exact = []
            for shifts in itertools.product(range(-2, 3), repeat=3):
                vals = [u + k for u, k in zip(base, shifts, strict=True)]
                exact.append(Q(vals[0] - vals[1], min(vals)))
            self.assertEqual(v.extremes(scores, "p", "q", 2), (min(exact), max(exact)))

    def test_low_input(self):
        with self.assertRaisesRegex(ValueError, "invalid period"):
            v.extremes({"quantized": 25000, "zero": 52000})

    def test_orders_ties(self):
        options = dict.fromkeys(f.LABELS, 7)
        options["parity"] = 5
        options["joint"] = 5
        self.assertEqual(forecast.order(options)[0], ["joint", "parity"])
        del options["signed"]
        with self.assertRaisesRegex(ValueError, "menu"):
            forecast.order(options)

    def test_counterexample(self):
        # A lower typical minimum on one side can lose on the worse side.
        row1 = {"quantized": {"tt": 150000}, "zero": {"tt": 200000}}
        row2 = {"quantized": {"tt": 210000}, "zero": {"tt": 150000}}
        q = v.compare([row1, row2], "tt")
        self.assertEqual(q["wins_ties_losses"], [1, 0, 1])
        self.assertEqual(q["stable_wins_ambiguous_losses"], [0, 1, 1])
        self.assertEqual(q["mean_difference"], v.digest(Q(1, 30)))
        self.assertEqual(q["leave_one_out"], [v.digest(Q(-1, 3)), v.digest(Q(2, 5))])

    def test_transition(self):
        q = v.transition([(-1, 1), (-1, 0), (1, 1), (0, 0), (0, 1)])
        self.assertEqual(
            [q[k] for k in ("flips", "agree_strict", "ties", "total")], [1, 1, 3, 5]
        )

    def test_hold_and_units(self):
        view = mock()
        evidence.timing(view)
        view["hold_slack_fs"][1] = 1
        with self.assertRaisesRegex(ValueError, "timing"):
            evidence.timing(view)

    def test_a_qualified_view_needs_more_than_route_drc(self):
        row = fixture()
        self.assertEqual(v.errors(row), [])
        row["antenna"] = 1
        row["views"]["ss"]["signal_annotation"] = False
        row["views"]["tt"]["limit_violations"] = 1
        row["views"]["ff"]["hold_fs"] = -1
        row["connectivity"]["disconnected"] = ["broken"]
        self.assertEqual(
            v.errors(row),
            ["antenna", "disconnected", "ff_hold", "ss_annotation", "tt_electrical"],
        )

    def test_missing_denominator(self):
        row = {k: {"tt": 50000, "qualified": False} for k in f.LABELS}
        rules = dict.fromkeys(forecast.SELECTORS, "direct")
        results = v.ranks([row], "tt", [rules])
        self.assertIsNone(results["quantized"]["eligible_mean_pct"])
        self.assertEqual(results["quantized"]["eligible"], 0)
        self.assertEqual(results["ticks"]["wins_including_ties"], 1)

    def test_preparation_alone_cannot_be_routed_evidence(self):
        with self.assertRaisesRegex(ValueError, "alternate provenance"):
            evidence.scope(
                {
                    "primary": False,
                    "device_tested": False,
                    "approval": False,
                    "native_control": evidence.contract.DIGEST,
                    "stage": "prepare",
                },
                "left",
            )

    def test_control_is_not_a_method(self):
        self.assertNotIn("separate", f.LABELS)
        self.assertEqual(len(f.LABELS), 7)


if __name__ == "__main__":
    unittest.main()
