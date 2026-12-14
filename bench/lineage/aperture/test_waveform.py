"""Clock and logic counterexamples that cannot be detected from the last bits."""

import unittest

from . import simulate, waveform
from .test_prime import miniature


class Waveforms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case, cls.data, _, cls.meta = miniature(1000)

    def inspect(self, rows, limits=(250, 240)):
        observation = simulate.review(rows, self.meta)
        self.assertEqual(observation["state"], "qualified")
        doc = {"observations": observation, "model": self.meta}
        return waveform.inspect(
            rows, doc, self.case, {k: limits for k in self.meta["registers"]}
        )

    def test_clean(self):
        r = self.inspect(self.data)
        self.assertTrue(r["passes"])
        self.assertEqual(r["pulse_intervals"], 17 * len(self.meta["registers"]))
        self.assertAlmostEqual(r["shortest_prime_ps"], 1000)
        self.assertAlmostEqual(r["smallest_width_margin_ps"], 650)

    def test_limits_are_directional(self):
        r = self.inspect(self.data, (901, 100))
        self.assertEqual(r["width_violations"], 12)
        r = self.inspect(self.data, (100, 901))
        self.assertEqual(r["width_violations"], 6)
        self.assertFalse(r["passes"])

    def test_recrossing(self):
        data = [row.copy() for row in self.data]
        i = 1 + self.meta["columns"].index(self.meta["targets"][0] + "/Q")
        for row in data:
            if 70000 < row[0] * 1e12 < 70100:
                row[i] = 1.2
        r = self.inspect(data)
        self.assertFalse(r["passes"])
        self.assertEqual(r["targets"][0]["signs"], [1, 0])
        self.assertAlmostEqual(r["tail_rail_margin"], 0.2)

    def test_tail_ambiguity_and_preload_bracket(self):
        data = [row.copy() for row in self.data]
        i = 1 + self.meta["columns"].index(self.meta["targets"][0] + "/Q")
        data[-5][i] = 0.39
        r = self.inspect(data)
        self.assertFalse(r["passes"])
        self.assertLess(r["tail_rail_margin"], 0)
        self.assertEqual(waveform.bracket([1, 2, 3], [1, 5, 0], 2), (5, 5, 5))
        self.assertEqual(waveform.bracket([1, 2, 3], [1, 5, 0], 2.5), (5, 2.5, 0))
        self.assertLess(waveform.rails([0.19, 0.21], 0, 1), 0)
        with self.assertRaises(ValueError):
            waveform.bracket([1], [0], 4)

    def test_change_must_follow_capture(self):
        t = [65001, 65100, 65200]
        for new in (0, 1):
            z = [1 - new, new, new]
            self.assertTrue(
                waveform.transitions(t, z, 1, 1 - new, new, new, 65005)["clean"]
            )
            self.assertFalse(
                waveform.transitions(t, z, 1, 1 - new, new, new, 65110)["clean"]
            )
