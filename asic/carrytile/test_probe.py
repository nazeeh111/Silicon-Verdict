"""Small corruption and direction checks for the routed observation reader."""

import unittest

from firmware.carrytile import Trial

from . import probe, probe_check


class Observations(unittest.TestCase):
    def test_matching(self):
        for before in range(16):
            for after in range(16):
                for start in (0, 1, 4, 5):
                    direction, stable = probe_check.screen(before, after, (5, start, 2))
                    self.assertEqual(
                        direction, (before & 5) == start and (after & 5) == 5 - start
                    )
                    self.assertEqual(stable, (before & 2) == (after & 2))
        for bad in ((0, 0, 0), (1, 2, 4), (5, 4, 1)):
            with self.assertRaises(ValueError):
                probe_check.screen(7, 0, bad)

    def test_read_only(self):
        text = probe.bench(["_116_/D", "carry_branch/X"]).decode()
        self.assertIn("assign observed[0]=unit_under_test._116_.D;", text)
        self.assertNotIn("force ", text)
        self.assertEqual(text.count("PORTS %0d"), 1)
        for names in (
            ["f/X", "a/Q"],
            ["d/A", "d/A"],
            ["f/D", "x/9"],
            ["f/D", "x/Q ;"],
            ["a/X", "bad"],
        ):
            with self.assertRaises(ValueError):
                probe.bench(names)

    def test_integer_classes(self):
        for f in range(3):
            for c in (0, 1):
                for k in range(33):
                    trial = Trial(f, k, c, False, False)
                    for b in range(32):
                        for sign in (0, 1):
                            self.assertEqual(
                                probe_check.expected_directions(trial, b, sign),
                                b <= k and (int(b < k) ^ c) == sign,
                            )
