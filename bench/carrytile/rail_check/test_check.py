"""Small independent checks. The CLI exercises both full 190-event plans."""

import unittest
from fractions import Fraction as F

from bench.model import digest

from .. import collect, fixture, selector
from .. import protocol as p
from .check import Window, rehearse, stress, subtract, window


class Rail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = fixture.settings(selector.MODES[0])
        cls.plan = p.plan(cls.cfg)
        cls.event = ["sample", selector.FIRST, "addition", 0, 40000]
        cls.raw = fixture.make_trace(cls.cfg, cls.event, cls.plan)

    def test_pretests(self):
        expected = {
            "carrytile-matched": "3f7a2e5144b587f8c7bc4e3b4a1a6f6447f1c960dc166f3b6f2affcce841ae65",
            "carryfliptile-matched": "c68025573b171d4d95be48f606da5b1058a5a4e205305ccb58c1ed34022e1bc0",
        }
        for mode, stamp in expected.items():
            plan = p.plan(fixture.settings(mode))
            self.assertEqual(digest(p.canonical(plan)), stamp)
            self.assertEqual(len(plan["events"]), 190)
            self.assertEqual(plan["decision"], "HOLD")
            self.assertIn(self.event, plan["events"])

    def test_flat_and_perturbed_observations_match(self):
        changed = stress(self.raw)
        self.assertNotEqual(self.raw, changed)
        baseline = collect.observe(self.event, self.plan, self.raw)
        self.assertTrue(any(baseline["word_xor"]))
        self.assertEqual(collect.observe(self.event, self.plan, changed), baseline)
        self.assertEqual(window(self.raw, self.cfg), (F("22.3665"),) * 3)

    def test_interior_minimum(self):
        # Integrate the two clipped triangles explicitly. At x = 3/4 both
        # slopes balance. Checking only endpoints misses this minimum.
        def triangles(x):
            return (
                F("22.3665")
                + F("0.0375") * (1 - x) ** 2
                + F("0.0125") * x**2
                - F("0.0125")
            )

        bounds = window(stress(self.raw), self.cfg)
        self.assertEqual(bounds, (triangles(F(3, 4)), triangles(F(1, 2)), triangles(0)))
        self.assertLess(bounds.low, min(triangles(0), triangles(1)))

    def test_matched_controls(self):
        for arm, mean in (
            ("addition", "2.2165"),
            ("masked_addition", "2.2165"),
            ("bypass", "1.209"),
        ):
            levels = []
            for branch in (arm, arm + "_held"):
                event = [*self.event[:2], branch, *self.event[3:]]
                self.assertIn(event, self.plan["events"])
                levels.append(
                    window(
                        stress(fixture.make_trace(self.cfg, event, self.plan)), self.cfg
                    )
                )
            radius = F("0.028125")
            self.assertEqual(
                subtract(*levels), Window(F(mean) - radius, F(mean), F(mean) + radius)
            )

    def test_reject_declared_and_wrong_grid(self):
        with self.assertRaisesRegex(ValueError, "synthetic only"):
            window(self.raw, {**self.cfg, "source": p.DECLARED})
        with self.assertRaisesRegex(ValueError, "fixture grid"):
            window(self.raw.replace(b"193000,", b"193001,"), self.cfg)
        with self.assertRaisesRegex(ValueError, "E layout"):
            rehearse("carrytile")


if __name__ == "__main__":
    unittest.main()
