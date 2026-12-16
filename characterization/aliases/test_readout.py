"""Exercise malformed controls and quantization independently of transistor timing."""

import unittest

from . import decks as d
from . import readout as r


def row(mode, label):
    a, b, mask, t = d.trial(label, "d")
    return {"a": a, "mode": mode, "preload": b, "mask": mask, "period_ps": t}


class Samples(unittest.TestCase):
    def test_rails(self):
        self.assertIsNone(r.quantize([0.19, 0.2, 0.21]))
        self.assertIsNone(r.quantize([0.1, 0.9]))
        self.assertEqual(r.quantize([0.8, 1, 1.05]), 1)
        self.assertEqual(r.quantize([-0.1, 0.01, 0.2]), 0)

    def test_grid(self):
        self.assertEqual(len(set(d.cases())), 17)
        for mode in d.MODES:
            for name in (*d.CASES, *d.MASKS):
                info = row(mode, name)
                for n in range(4):
                    q = r.oracle(info, n)
                    self.assertEqual(len(q), 124)
                    self.assertEqual(q[120:], [(n >= 1), (n >= 2), (n >= 3), 0])
            for label, result in zip(d.CASES, (26, 28, 140), strict=True):
                self.assertEqual(
                    r.fields(r.oracle(row(mode, label), 2))["bytes"], [result] * 8
                )
        with self.assertRaises(ValueError):
            d.trial("idle", "b")

    def test_control_and_collateral(self):
        source = row("four", "short")
        target = r.oracle(source, 2)
        alt = target.copy()
        alt[48] ^= 1
        self.assertFalse(r.wrong(alt, target, True))
        one = {"valid": True, "settled": target, "veto": {}, "rail_aJ": 1}
        two = {**one, "settled": alt}
        result = r.combine({"base": one, "fine": two}, source)
        self.assertEqual(result["differences"], [48])
        self.assertIsNone(result["verdict"]["bytes"][0])
        self.assertTrue(result["verdict"]["bit"][0])
        self.assertFalse(result["all_correct"])
        for i in [0, 9, 16, 31, 36, 40, 119, 120, 123]:
            alt = target.copy()
            alt[i] ^= 1
            self.assertEqual(r.wrong(alt, target, True), [i])
            res = r.combine(
                {"base": one, "fine": {**two, "valid": False, "settled": alt}}, source
            )
            self.assertFalse(res["valid"])
            self.assertIsNone(res["verdict"])

    def test_edge_count(self):
        levels = [0, 0, 1, 1, 0, 0, 1, 1, 0]
        samples = [[i * 1e-9, v * 1.2] for i, v in enumerate(levels)]
        self.assertTrue(r.crossing_pairs(samples, 1, [1500, 5500])["valid"])
        self.assertFalse(r.crossing_pairs(samples, 1, [1500])["valid"])
        self.assertFalse(r.crossing_pairs(samples[:-1], 1, [1500, 5500])["valid"])
        self.assertFalse(r.crossing_pairs(samples, 1, [1500, 3500])["valid"])
