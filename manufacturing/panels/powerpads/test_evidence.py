"""Corrupt the real reports and challenge the independent overlay decoder."""

import copy
import unittest
from struct import pack

from . import export, verify


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.geo, cls.receipt = verify.read()

    def test_immutable(self):
        proof = verify.validate(self.report, self.geo)
        self.assertEqual(proof["unmodified_extraction_prediction"], "failed")
        self.assertTrue(proof["same_bare_spice"])
        self.assertEqual(proof["fixed_fill_delta_fF"], "2.02548")
        self.assertEqual(
            sum(v["capacitors"] for v in self.report["networks"].values()), 1028257
        )
        self.assertEqual(proof["decision"], "HOLD")

    def test_changed_results(self):
        for key in ("bare", "expanded", "filler"):
            bad = copy.deepcopy(self.report)
            bad["layouts"][key]["devices"]["width"]["match"] = True
            with self.subTest(key), self.assertRaises(ValueError):
                verify.validate(bad, self.geo)
        bad = copy.deepcopy(self.report)
        bad["layouts"]["filler"]["drc"]["checks"].remove("antenna")
        with self.assertRaises(ValueError):
            verify.validate(bad, self.geo)
        bad = copy.deepcopy(self.report)
        bad["networks"]["bare"]["ext_counts"]["cap"] = 643927
        with self.assertRaises(ValueError):
            verify.validate(bad, self.geo)
        bad = copy.deepcopy(self.geo)
        bad["neighbors"]["orientations"] -= 1
        with self.assertRaises(ValueError):
            verify.validate(self.report, bad)

    def test_shape(self):
        payload = pack(
            ">10H10i2H",
            4,
            0x800,
            6,
            0xD02,
            10,
            6,
            0xE02,
            0,
            44,
            0x1003,
            0,
            0,
            0,
            10,
            5,
            10,
            5,
            0,
            0,
            0,
            4,
            0x1100,
        )
        src = b"abcdef" + payload + b"123"
        hint = {"position": 6, "length": 64, "sha256": export.digest(payload)}
        self.assertEqual(
            export.remove(src, hint, 0), (b"abcdef123", [(10, 0, 0, 5, 10)])
        )
        with self.assertRaisesRegex(ValueError, "purpose"):
            export.remove(src, hint, 22)
        damaged = bytearray(src)
        damaged[34] ^= 1
        with self.assertRaisesRegex(ValueError, "boundary"):
            export.remove(bytes(damaged), hint, 0)


if __name__ == "__main__":
    unittest.main()
