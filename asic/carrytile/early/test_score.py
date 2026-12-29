"""Test the prospective scorer on the old eight-bit layouts before reading new paths."""

import json
import unittest
from fractions import Fraction as Q
from itertools import product

from bench.carrytile.orders import reference, schedule

from . import forecast as f
from . import score as s


def historic():
    b, v = reference.read()
    raw = schedule.read()[0]
    duplicate = {}
    for mode, (base, _) in f.MODES.items():
        for t in f.CORNERS:
            name = base + "-f8"
            view = v[name + "-" + t]
            duplicate[mode, t] = {
                "sums": [
                    [
                        [
                            [
                                [raw[name, t, u, c, l, i, e] for i in range(32)]
                                for e in (0, 1)
                            ]
                            for c in (0, 1)
                        ]
                        for u in (0, 1)
                    ]
                    for l in (0, 1)
                ],
                "bypass": [b[name + "-" + t][j : j + 2] for j in range(0, 8, 2)],
                "control_fs": view["unrestricted"]["control_fs"],
                "taps": [view["taps_fs"][k] for k in ("rise", "fall")],
            }
    return duplicate


class Historic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = historic()
        cls.result = s.study(cls.old)

    def test_control_membership(self):
        old = json.loads((schedule.ROOT / "controls.json").read_bytes())
        for d, t, m in product(f.DEPTHS, f.CORNERS, (0, 1)):
            actual = self.result["clocks"][f"{d}/{t}"]["floors"][str(m)]
            expected = old["panels"][f"8/{t}/{m}"]
            for k, level in product(s.ARMS, s.LEVELS):
                self.assertEqual(actual[k][level]["mass"], expected[k][level]["mass"])
                self.assertEqual(
                    actual[k][level]["requests_ps"], expected[k][level]["ticks_ps"]
                )

    def test_no_improvement_if_repeated(self):
        verdict = self.result["verdict"]
        self.assertEqual(verdict["improved_pairs"], 0)
        self.assertFalse(verdict["primary"])
        self.assertFalse(verdict["linear_beats_transfer"])
        self.assertFalse(verdict["coverage_prediction"])
        for result in self.result["errors"].values():
            self.assertEqual(Q(result["transfer"]["mae_fs"]), 0)

    def test_clearance_reference(self):
        expected = f.evidence()
        for mode, (base, _) in f.MODES.items():
            for t, c in product(f.CORNERS, (0, 1)):
                key = f.key(mode, t, c)
                self.assertEqual(
                    self.result["clearance_fs"][key], expected[8, base, t, c][0]
                )

    def test_vacuous_control(self):
        table = {k: {**v, "control_fs": 125000000} for k, v in self.old.items()}
        got = s.study(table)["verdict"]
        self.assertEqual(got["by_depth"]["108"]["empty"], 6)
        self.assertEqual(got["by_depth"]["108"]["positive_unchanged"], 0)
        self.assertFalse(got["coverage_prediction"])

    def test_direction(self):
        # A different endpoint after selecting the local complement is unsupported.
        import copy

        table = copy.deepcopy(self.old)
        scores = table["carrytile-b108", "tt"]["sums"][0]
        scores[0][0][1][0] = 90000000
        scores[1][0][0][1] = 91000000
        with self.assertRaisesRegex(ValueError, "unstable nomination"):
            s.clock(table)


if __name__ == "__main__":
    unittest.main()
