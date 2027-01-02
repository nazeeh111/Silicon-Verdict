"""Cross-check exact decisions on routed and independently generated cases."""

import copy
import itertools
import random
import unittest
from fractions import Fraction as Q

from . import check, cli, data, meter, panel, read_meter, solver


def model():
    return data.from_wire(dict(data.routes())["reserve-17-29"]) | {
        "coupling": "separate"
    }


def sample(rng, n):
    p = {
        "names": list("ABCDEF"[:n]),
        "lines": [
            [[rng.randint(1, 30), rng.randint(0, 30)] for _ in range(rng.randint(1, 3))]
            for _ in range(n)
        ],
        "shared_ppm": rng.choice([0, 200000, 600000]),
        "local_ppm": rng.choice([0, 1000, 100000, 1000000]),
        "tests": [
            [
                i,
                j,
                rng.randint(1, 2),
                rng.randint(1, 2),
                rng.choice([0, 1000, 50000]),
                rng.randint(1, 3),
            ]
            for i, j in itertools.combinations(range(n), 2)
        ],
        "budget": rng.randint(0, 3),
        "coupling": "separate",
    }
    return data.validate(p)


class Tests(unittest.TestCase):
    def test_result(self):
        p = model()
        s = solver.Solver(p)
        a = s.proof()
        b = panel.panel(s)
        self.assertEqual((check.verify(p, a), check.verify(p, b)), (2, 2))
        self.assertEqual((a["ratio"], b["ratio"]), ("1002001/1000000", "633917/536682"))
        self.assertEqual(cli.walk(p, a, "LR"), "Choose Fold")
        self.assertEqual(cli.walk(p, a, "RL"), "Choose Direct")
        self.assertEqual(cli.walk(p, a, "LL"), "Choose Delta")
        self.assertEqual(cli.walk(p, a, "RR"), "Choose Fold")
        self.assertEqual(s.baseline(True), Q(a["ratio"]))
        for doc in (a, b):
            for key, value in (
                ("ratio", "1"),
                ("ratio", "2"),
                ("input", "unknown"),
                ("strategy", None),
                ("adversary", {}),
            ):
                with self.assertRaises((ValueError, KeyError)):
                    check.verify(p, doc | {key: value})
        bad = copy.deepcopy(a)
        bad["strategy"]["branches"][0] = None
        with self.assertRaises(ValueError):
            check.verify(p, bad)
        bad = copy.deepcopy(b)
        bad["strategy"]["branches"][0]["test"] = 5
        with self.assertRaises(ValueError):
            check.verify(p, bad)
        bad = copy.deepcopy(a)
        leaf = next(v for v in bad["adversary"].values() if "worlds" in v)
        leaf["worlds"][0][1][0] = "0"
        with self.assertRaises(ValueError):
            check.verify(p, bad)

    def test_tie_cost(self):
        p = {
            "names": ["A", "B", "C"],
            "lines": [[[1, 10]], [[100, 0]], [[1, 10]]],
            "shared_ppm": 500000,
            "local_ppm": 0,
            "coupling": "separate",
            "budget": 2,
            "tests": [[0, 1, 1, 1, 0, 1], [0, 2, 1, 1, 0, 1]],
        }
        b = panel.panel(solver.Solver(p))
        self.assertEqual(check.verify(p, b), 1)
        self.assertEqual(b["strategy"]["test"], 1)

    def test_meter(self):
        p = model()
        for lost, upper in enumerate([1000, 144855, 269942]):
            d = meter.plan(p, 1000, lost)
            self.assertEqual(d["upper_ppm"], upper)
            read_meter.verify(p, d, 1000, lost)
            for key, v in (
                ("upper_ppm", upper - 1),
                ("square", "1"),
                ("square", "2"),
                ("input", ""),
                ("tests", [0]),
            ):
                with self.assertRaises(ValueError):
                    read_meter.verify(p, d | {key: v}, 1000, lost)
        d = meter.plan(p, 1000)
        self.assertEqual(d["read"], [1, 2, 3])
        values = {"Delta": "27000.1", "Direct": 26900, "Fold": 29000}
        self.assertEqual(meter.choose(p, d, values, 1000, 0)["choice"], "Direct")
        with self.assertRaises(ValueError):
            meter.choose(p, d, values | {"Fold": 1}, 1000, 0)
        del values["Fold"]
        with self.assertRaises(ValueError):
            meter.choose(p, d, values, 1000, 0)
        meter.choose(p, meter.plan(p, 1000, 1), values, 1000, 1)
        with self.assertRaises(ValueError):
            read_meter.verify(p, d, 0, 0)
        with self.assertRaises(ValueError):
            read_meter.verify(p, d, 1000, 1)
        tied = d | {"tests": [0, 5], "read": [0, 1, 2, 3]}
        meter.choose(p, tied, values | {"Butterfly": 36000, "Fold": 29000}, 1000, 0)

    def test_relative(self):
        from .relative import interpret

        p = model()
        v = {"Delta": "23960.168", "Fold": "25760.736"}
        fixed = meter.choose(p, meter.plan(p, 1000, 1), v, 1000, 1)
        rel = interpret(p, 1000, v)
        self.assertEqual(Q(fixed["conditional_ratio"]), Q(2995021, 2904807))
        self.assertGreater(Q(rel["every_choice"]["Delta"]), Q(131, 100))
        self.assertEqual(
            rel["every_choice"],
            interpret(p, 1000, {k: str(Q(y) * 49) for k, y in v.items()})[
                "every_choice"
            ],
        )
        with self.assertRaises(ValueError):
            interpret(p, 1000, v | {"Direct": 8})

    def test_unseen(self):
        rng = random.Random(321091)
        for step in range(30):
            p = sample(rng, 2 + step % 3)
            w = rng.choice([0, 1000, 40000, 1000000])
            d = meter.plan(p, w, step % 3)
            read_meter.verify(p, d, w, step % 3)
            p["coupling"] = ("shared", "separate", "one-free")[step // 3 % 3]
            if step % 5 == 0:
                p["ranked"] = 2
            s = solver.Solver(p)
            a, b = s.proof(), panel.panel(s)
            check.verify(p, a)
            check.verify(p, b)
            self.assertLessEqual(Q(a["ratio"]), Q(b["ratio"]))
            self.assertEqual(Q(b["ratio"]), s.baseline())

    def test_conflicts(self):
        from .diagnose import analyze

        p = model()
        readings = {"Delta": "1000", "Direct": "1000", "Fold": "1000"}
        self.assertEqual(analyze(p, readings, 0)["result"], "COMPATIBLE ONLY")
        readings["Fold"] = "2200"
        z = analyze(p, readings, 0)
        self.assertEqual(
            z["smallest_conflicts"], [["Delta", "Fold"], ["Direct", "Fold"]]
        )
        self.assertEqual(
            z["minimum_factor"],
            analyze(p, {k: str(Q(v) / 57) for k, v in readings.items()}, 0)[
                "minimum_factor"
            ],
        )
        special = sample(random.Random(2), 3)
        special.update(
            lines=[[[1, 1]], [[1, 1]], [[1, 1]]],
            local_ppm=0,
            shared_ppm=900000,
            coupling="one-free",
        )
        # Every two values fit by choosing a different exceptional row.
        # No single exceptional row makes three distinct values consistent.
        case = {"A": 15, "B": 18, "C": 22}
        ans = analyze(special, case, 0)
        self.assertEqual(ans["smallest_conflicts"], [["A", "B", "C"]])
        self.assertEqual(ans["minimum_factor"], "6/5")
        self.assertEqual(ans["first_compatible_ppm"], 200000)
        self.assertEqual(analyze(special, case, 199999)["result"], "HOLD")
        self.assertEqual(analyze(special, case, 200000)["result"], "COMPATIBLE ONLY")

    def test_fallback(self):
        from . import guard

        p = model()
        d = guard.plan(p)
        self.assertEqual(guard.verify(p, d), 2)
        self.assertEqual(d["fallback"], "1002001/1000000")
        with self.assertRaises(ValueError):
            guard.verify(p, d | {"tests": [0, 1]})
        with self.assertRaises(ValueError):
            guard.verify(p, d | {"fallback": "1"})
        with self.assertRaises(ValueError):
            guard.follow(p, d, "X")
        for raw in itertools.product("LR", repeat=3):
            answer = guard.follow(p, d, "".join(raw))
            self.assertTrue(answer.startswith("Forecast-independent"))
        bad = copy.deepcopy(d)
        branch = next(i for i, v in enumerate(bad["choices"]) if v is not None)
        bad["choices"][branch] = None
        with self.assertRaises(ValueError):
            guard.verify(p, bad)

    def test_controller(self):
        # A comparator cycle with exact ties is feasible. A strict
        # step around that same cycle makes it impossible.
        p = sample(random.Random(1), 3)
        p.update(
            lines=[[[1, 9]]] * 3,
            shared_ppm=0,
            local_ppm=0,
            tests=[[0, 1, 1, 1, 0, 1], [1, 2, 1, 1, 0, 1], [2, 0, 1, 1, 0, 1]],
            budget=3,
        )
        s = ((0, 0), (1, 0), (2, 0))
        self.assertIsNotNone(solver.Solver(p).node(s))
        p["tests"][0][3] = 2
        self.assertIsNone(solver.Solver(p).node(s))
        with self.assertRaises(ValueError):
            solver.Solver(p, max_nodes=0).proof()
        with self.assertRaises(ValueError):
            data.from_wire(
                ["wire-1", ["A", "B"], [17], [[[1, 1]], []], None, [0, 0, 0]]
            )
