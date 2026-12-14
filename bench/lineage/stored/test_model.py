"""Synthetic boundary and scoring counterexamples. All inputs are femtoseconds."""

import unittest

from . import model as m


def corners(value):
    return {c: value for c in m.base.CORNERS}


def view(t=0, gap=50001, ctr=950_000):
    a = 1_000_000 + t
    x = [
        [a - 20_000, a],
        [a - 10_000, a - 1],
        [a + gap, a + gap + 100],
        [a + gap + 10, a + gap + 25],
        [ctr, ctr],
    ]
    return corners(x)


class Timing(unittest.TestCase):
    floor = corners(800_000)
    hold = corners(25100)

    def rate(self, *views):
        return m.record(views or [view()], self.floor, self.hold, "direct")["0"][
            "uncertainty"
        ]["25"]

    def test_clock_setting_and_perturbation_are_strict(self):
        self.assertFalse(self.rate(view(gap=50_000))["passes"])
        self.assertEqual(
            self.rate(view())["open_fs"]["ss"],
            {
                "lower_fs": 1025000,
                "upper_fs": 1025001,
                "midpoint_twice_fs": 2050001,
                "half_width_twice_fs": 1,
            },
        )
        self.assertFalse(self.rate(view(ctr=1000001))["passes"])
        self.floor = dict(self.floor, ff=1000001)
        self.assertFalse(self.rate(view())["passes"])

    def test_same_edge_hold_is_a_separate_gate(self):
        self.hold = dict(self.hold, tt=25000)
        x = self.rate(view())
        self.assertFalse(x["passes"])
        self.assertFalse(x["open_fs"])
        self.assertEqual(x["width_fs"], 1)

    def test_joint_rejects_nonoverlapping_individual_clocks(self):
        a, b = view(), view(125000)
        self.assertTrue(self.rate(a)["passes"] and self.rate(b)["passes"])
        self.assertFalse(self.rate(a, b)["passes"])

    def test_reserve_and_directions(self):
        a = view(gap=550000)
        x = m.record([a], self.floor, self.hold, "direct")
        self.assertTrue(x["0"]["uncertainty"]["25"]["passes"])
        self.assertFalse(x["250"]["uncertainty"]["25"]["passes"])
        self.assertLess(m.aperture([a], self.floor, self.hold, "alternative", 0)[0], 0)

    def test_remove_setup_at_matched_end_and_ignore_negative_hold(self):
        x = m.arrivals(
            corners([[1000000, 1200000]] * 4),
            corners({"1": [[100000, h] for h in (-55000, 0, 3000, 12000)]}),
            1,
            corners(850000),
        )
        self.assertEqual(
            x["tt"],
            [
                [650000, 950000],
                [650000, 950000],
                [647000, 950000],
                [638000, 950000],
                [850000] * 2,
            ],
        )

    def test_invalid_time_and_missing_copy(self):
        for k in range(5):
            a = view()
            a["ss"] = a["ss"][:k] + a["ss"][k + 1 :]
            with self.assertRaises(ValueError):
                self.rate(a)
        corrupt = view()
        corrupt["ff"][1][0] = True
        with self.assertRaises(ValueError):
            self.rate(corrupt)
