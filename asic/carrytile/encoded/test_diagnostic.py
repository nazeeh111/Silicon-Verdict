"""Adversarial tests for the later diagnostic and paired sensitivity analysis."""

import json
import tempfile
import unittest
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path

from . import identity as ident
from . import mapping, sensitivity, visibility
from .design import MODES, WIDTHS, WORD


class Diagnostic(unittest.TestCase):
    def test_one_request_is_sufficient(self):
        root = mapping.RECORDS / "identity"
        ident.report(root, False)
        self.assertEqual(ident.search(), (0x0003FF7F, 0x001C0000))
        for setting in (1, 2):
            # Independently decode the bus request and response bank.
            lines = ident.request(setting).splitlines()
            words = [int(v, 16) for v in lines[1:]]
            self.assertEqual(len(words), 128)
            self.assertEqual(words[:3], [65536] * 3)
            self.assertEqual(
                words[15:18], [0x39800, 0x3C000 + setting, 0x3C000 + setting]
            )
            self.assertEqual(words[72:74], [0x3C1AD] * 2)
            stored = {}
            for op in words[3:15]:
                key = (op >> 8) & 255
                stored[key] = op & 255

            def u32(addr, stored=stored):
                return sum(stored[addr + j] << (8 * j) for j in range(4))

            self.assertEqual(
                (u32(0x94), u32(0x80), u32(0x84)), (ident.A, ident.Q, ident.Q)
            )
            results = {}
            for mode, width in product(MODES, WIDTHS):
                key = mapping.name(mode, width)
                raw = (root / (key + "-mapped.bin")).read_bytes()
                offset = (setting - 1) * 324 + 54
                bank = raw[offset : offset + 27]
                self.assertEqual(bank[24:], bytes.fromhex("ad00f4"))
                data = int.from_bytes(bank[:8], "little")
                self.assertEqual(ident.identify(data, setting), key)
                self.assertEqual(
                    ident.identify(data, 3 - setting),
                    mapping.name(MODES[1 - MODES.index(mode)], width),
                )
                results[key] = data
                # The same value returned at the opposite address produces a
                # plausible label if the operator records the wrong setting.
                for bit in range(64):
                    with self.assertRaises(ValueError):
                        ident.identify(data ^ (1 << bit), setting)
            self.assertEqual(
                min((a ^ b).bit_count() for a, b in combinations(results.values(), 2)),
                21,
            )
            for mode in MODES:
                xs = [results[mapping.name(mode, w)] for w in WIDTHS]
                self.assertEqual(
                    sorted((a ^ b).bit_count() for a, b in combinations(xs, 2)),
                    [21, 21, 22],
                )

    def test_status_or_direction_disagreement(self):
        key = mapping.name(MODES[0], 8)
        raw = (mapping.RECORDS / "identity" / (key + "-mapped.bin")).read_bytes()
        for i in (0, 26, 54, 80, 81, 108, 216, 324, 400, -1):
            damaged = bytearray(raw)
            damaged[i] ^= 1
            with self.assertRaises(ValueError):
                ident.check_one(key, damaged, "mapped")
        with tempfile.TemporaryDirectory() as t, self.assertRaises(FileNotFoundError):
            ident.report(Path(t), False)

    def test_missing_outcomes(self):
        trial = sensitivity.audit([(0, 0), (1, 0)], [(8, -3), (8, 5)], 0)
        # Four of eight and two of eight remain. The sign of the unweighted
        # visible-only decision changes and incurs one unit of excess period.
        self.assertEqual(trial["visible"], "6")
        self.assertEqual(Fraction(trial["visible_mean_fs"]), -Fraction(1, 3))
        self.assertEqual(trial["whole_mean_fs"], "1")
        self.assertEqual(Fraction(trial["omitted_mean_to_tie_fs"]), Fraction(1, 5))
        self.assertEqual(trial["fixed_choice_regret_fs"], "1")
        with self.assertRaises(ValueError):
            sensitivity.audit([(0, 1)], [(3, -1)], 0)

    def test_order_intersection(self):
        raw = sensitivity.study()
        self.assertEqual(raw, (mapping.RECORDS / "sensitivity.json").read_bytes())
        groups = json.loads(raw)["panels"]
        self.assertEqual(len(groups), 54)
        for w, t in product(WIDTHS, visibility.CORNERS):
            # For a fixed request, all four targets impose the same bit value
            # wherever they overlap. Count successful truth assignments directly.
            n = 0
            for c, k in product((0, 1), range(33)):
                bits = [bit for m in MODES for bit in visibility.targets()[m, t, c, k]]
                unique = sorted(set(bits))
                hits = 0
                for assignments in product((0, 1), repeat=len(unique)):
                    q = dict(zip(unique, assignments, strict=True))
                    hits += all(i < w or q[i] == (c ^ int(i < k)) for i in bits)
                n += hits * (1 << (64 - min(k + 1, 32) - len(unique)))
            for mode in MODES:
                item = groups[f"{mode}/{t}/{w}/all"]
                both = item["both_orders"]
                self.assertEqual(int(both["visible"]), n)
                self.assertEqual(item["single"]["whole_mean_fs"], both["whole_mean_fs"])
                self.assertLessEqual(
                    Fraction(both["cap_lower_fs"]), Fraction(both["whole_mean_fs"])
                )
                self.assertGreaterEqual(
                    Fraction(both["cap_upper_fs"]), Fraction(both["whole_mean_fs"])
                )
                if w == 32:
                    self.assertEqual(n, 2 * (WORD + 1) ** 2)
                    self.assertIsNone(both["omitted_mean_to_tie_fs"])
        self.assertEqual(
            sum(
                Fraction(x["fixed_choice_regret_fs"]) != 0
                for panel in groups.values()
                for x in panel.values()
            ),
            0,
        )


if __name__ == "__main__":
    unittest.main()
