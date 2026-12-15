"""Check declarations against the source and two independent pulse models."""

import unittest

from manufacturing.records import digest, formatted

from . import logic
from . import stage as s


class FourWay(unittest.TestCase):
    def test_roles(self):
        for mode, (flip, size) in s.VARIANTS.items():
            plan = s.files(mode)
            self.assertIn('tiles: "' + size + '"', plan["info.yaml"])
            for i in range(6, 14):
                m = logic.role(mode, i)
                self.assertEqual(m, s.positions(mode)[i])
                self.assertIn(
                    f"sv_{s.METHODS[m]} lane_{i} (ui_in, q{i}, y{i});",
                    plan["src/project.v"],
                )
                self.assertEqual(sum(logic.role(mode, k) == m for k in range(6, 14)), 2)
            self.assertEqual(logic.role(mode, 10), 3 if flip else 2)

    def test_inputs(self):
        data = formatted(s.registration())
        self.assertEqual(s.INPUTS.read_bytes(), data)
        self.assertEqual(
            digest(data),
            "3aef93f0e06eb26c113887a4d2c3d605c15d5ddb6b6cf7045d585e5cce294eac",
        )
        self.assertEqual([len(set(s.draws())), s.TRIALS, s.CHECKS], [32, 788, 100864])
        self.assertNotIn(s.TARGET, s.draws())
        for key in ("four", "exchange4"):
            a, b = s.files(key), s.files(key + "wide")
            self.assertEqual([k for k in a if a[k] != b[k]], ["info.yaml"])

    def test_controls(self):
        self.assertEqual(logic.monitor_test()["period"], 16)
        self.assertEqual(
            logic.answer("four", 205, 2, 2),
            [205, 2, 11, 64, 2, 50] + [28] * 8 + [2, 163],
        )
        self.assertEqual(logic.answer("four", 205, 2, 3)[6:14], [141] * 8)
        for n in range(4):
            for mode in ("four", "exchange4"):
                for mask in range(16):
                    result = logic.answer(mode, 205, 2, n, mask)
                    for lane in range(6, 14):
                        want = 2
                        if mask & (1 << s.positions(mode)[lane]):
                            for _ in range(n):
                                want = (21 * 205 + 25 * want) % 256
                        self.assertEqual(result[lane], want)
                    self.assertEqual(result[-1], 160 + (1 << n) - 1)

    def test_closed_form(self):
        for i in range(256):
            for j in range(256):
                first = (21 * i + 25 * j) % 256
                second = (21 * i + 25 * first) % 256
                self.assertEqual(logic.expected("four", 10, i, j, 2, 15), second)
