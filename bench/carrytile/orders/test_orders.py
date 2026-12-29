"""Exercise the interval endpoints, ties and arithmetic checks."""

import itertools
import json
import random
import unittest

from . import positions, rehearse, schedule, solver


class Solver(unittest.TestCase):
    def test_inclusive_fast_strict_slow(self):
        g = 25_000
        self.assertEqual(solver.window([100_000, 200_000], g), (150, 149))
        self.assertFalse(solver.hit([100_000, 200_000], 150, g))
        self.assertEqual(solver.window([200_001, 100_000], g), (150, 150))
        for n in (149, 150, 151):
            self.assertEqual(solver.hit([100_000, 200_001], n, g), n == 150)
        self.assertEqual(solver.window([100_001, 201_000], g), (151, 150))
        with self.assertRaises(ValueError):
            solver.window([1, 2], -1)
        self.assertEqual(solver.solve([], g)[1]["common"], (0, (), None))

    def test_no_common_setting(self):
        cases = [(((50000, 101000), (102000, 153000)), 17)]
        mass, choices = solver.solve(cases, 0)
        self.assertEqual(mass, 17)
        self.assertEqual(choices["common"], (0, (), None))
        self.assertEqual(choices["separate"], (17, (75, 127), 0))

    def test_exhaustive_small_grids(self):
        rng = random.Random(142)
        for _ in range(96):

            def make():
                a = rng.randrange(1, 8)
                b = rng.randrange(1, 8)
                return (1000 * (100 + a) - 25_000, 1000 * (100 + b) + 25_000 + 1)

            cases = [
                ((make(), make()), rng.randrange(1, 13))
                for _ in range(rng.randrange(1, 17))
            ]
            _, calculated = solver.solve(cases, 0)
            for rule in ("common", "separate"):
                candidates = []
                for x, y in itertools.product(range(100, 109), repeat=2):
                    if rule == "common" and x != y:
                        continue
                    weight = sum(
                        n
                        for ((a, b), (c, d)), n in cases
                        if a + 25000 <= 1000 * x < b - 25000
                        and c + 25000 <= 1000 * y < d - 25000
                    )
                    candidates.append((-weight, x, y))
                w, u, v = min(candidates)
                self.assertEqual(calculated[rule][:2], (-w, (u, v) if w else ()))


class Results(unittest.TestCase):
    def test_all_integer_masses(self):
        raw = json.loads((schedule.ROOT / "results.json").read_bytes())
        probe = json.loads((schedule.ROOT / "positions.json").read_bytes())
        total = 2**65
        self.assertEqual(len(raw["panels"]), 18)
        self.assertEqual(raw["measurements"], 0)
        self.assertIs(raw["physical"], False)
        for label, row in raw["panels"].items():
            counts = row["counts"]
            self.assertEqual(counts["total"], total)
            self.assertTrue(
                0
                <= counts["strict_visible"]
                <= counts["strict"]
                <= counts["reversals"]
                <= total
            )
            self.assertLessEqual(counts["strict_visible"], counts["visible"])
            for choice in row["tolerances_fs"].values():
                self.assertTrue(
                    0
                    <= choice["common"]["count"]
                    <= choice["separate"]["count"]
                    <= choice["eligible"]
                    <= counts["strict_visible"]
                )
            if not label.endswith("encode"):
                continue
            for floor in positions.FLOORS:
                record = probe["observed"][label][str(floor)]
                for rule in ("common", "separate"):
                    trial = record[rule]
                    self.assertEqual(
                        sum(trial["by_minimum"].values()), trial["whole_count"]
                    )
                    self.assertEqual(
                        sum(trial["by_class"].values()), trial["whole_count"]
                    )
                    self.assertTrue(all(int(k) >= floor for k in trial["by_minimum"]))
                    if floor == 0 and not label.startswith("0/") and rule == "common":
                        self.assertEqual(trial["by_minimum"], {"0": total // 4})
                        self.assertEqual({k[2:] for k in trial["by_class"]}, {"0"})

    def test_mutate_the_mechanism(self):
        source = json.loads((schedule.ROOT / "results.json").read_bytes())
        sample = source["panels"]["8/tt/encode"]["witnesses"]["common"]
        case = sample["case"]
        arm = case["orders"][0]
        tick = sample["requests_ps"][0]
        self.assertEqual(
            rehearse.independent(case, arm, 0, "arithmetic", tick), case["after"]
        )
        for key, val in (
            ("registers", [arm["registers"][0] ^ 1, 0]),
            ("targets", [31, 30]),
            ("setting", arm["setting"] ^ 4),
        ):
            with self.assertRaises(ValueError):
                rehearse.independent(case, {**arm, key: val}, 0, "arithmetic", tick)
        with self.assertRaisesRegex(ValueError, "window"):
            rehearse.independent(case, arm, 0, "arithmetic", 1)
