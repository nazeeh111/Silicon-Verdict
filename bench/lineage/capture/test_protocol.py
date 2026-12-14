"""Check every planned comparison, including the shortest clock and the changing echo."""

import unittest
from decimal import Decimal
from types import SimpleNamespace

from characterization.transient.cone import drive
from scripts.archive_run import LIMIT, archive_limit

from ..aperture import decks, prime, simulate
from . import protocol as p
from . import run, truth


class Protocol(unittest.TestCase):
    def test_all_states(self):
        for case in p.forecast().values():
            pins = case["stimulus"]
            for last in (False, True):
                table = truth.states(pins[:2], pins[2:], last)
                for k, v in table.items():
                    self.assertEqual(run.expected(k, pins, last), v, k)
            target, refs, counter = p.labels(case)
            self.assertEqual(len(counter), 16)
            self.assertEqual(len(refs), 2 + int(pins[0] != pins[2]))
            for w in refs:
                self.assertNotEqual(
                    run.expected(w, pins, False), run.expected(w, pins, True)
                )
            for w in target:
                self.assertEqual(run.expected(w, pins, False), case["old"])
                self.assertEqual(run.expected(w, pins, True), case["new"])

    def test_all_midpoints(self):
        d = p.fixed()
        self.assertEqual(len(d["inputs"]), 48)
        self.assertEqual(len({x["deck"] for x in d["inputs"].values()}), 48)
        for key, item in d["inputs"].items():
            name, c, s = key.split("/")
            case = d["forecasts"][name]
            period = Decimal(item["period_ps"])
            goal = Decimal(case["corner"][c]["period_ps"])
            self.assertEqual(period, goal if s in ("center", "fine") else 8000)
            inputs, _ = simulate.command(case, float(period))
            original = drive(0, "clk", "clock", inputs["clk"], "1.2", 50)
            fixed = prime.retime(original)
            net = SimpleNamespace(bindings={"clk": "clock"})
            steps = decks.ports(fixed, net)["clk"]
            self.assertEqual(
                prime.shape(steps, period, False),
                {"initial_level": 0, "rises": 2, "falls": 2},
            )
            with self.assertRaises(ValueError):
                prime.shape(steps, period + Decimal("0.0001"), False)
            with self.assertRaises(ValueError):
                prime.shape(decks.ports(original, net)["clk"], period, False)
            self.assertEqual(
                case["corner"][c]["bits"]["stored"][:2],
                [case["new"] if case["order"] == "direct" else case["old"]] * 2,
            )

    def test_errors(self):
        with self.assertRaises(ValueError):
            run.expected("lane_17.sampled[4]", [0, 1, 0, 0], False)
        with self.assertRaises(ValueError):
            p.function("fir57", 0, 1)
        allowed = "audit-transient-stored-" + "b" * 40
        self.assertEqual(archive_limit(allowed), 2 * LIMIT)
        self.assertEqual(archive_limit(allowed + "a"), LIMIT)
        self.assertEqual(archive_limit(allowed.replace("stored", "copy")), LIMIT)
