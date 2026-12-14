"""Negative controls for the digital pin reading. No port is opened."""

import copy
import gzip
import json
import unittest

if __package__:
    from . import decode as d, formal
else:
    import decode as d
    import formal


class Pins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = d.parse((d.TRACE / "rtl.txt").read_bytes())[0]
        cls.reference = json.loads(
            (d.check.HERE / "linux-x64/dsp/frames.jsonl").read_bytes().splitlines()[6]
        )

    def test_inventory(self):
        report = d.inspect()
        self.assertEqual(len(report["bursts"]), 3)
        self.assertTrue(report["physical"] is report["approved"] is False)
        self.assertEqual([s["framing"] for s in report["controls"]], [0, 0, 0, 1, 1])
        self.assertEqual(
            [s["first_tx_minus_last_stop_end_ticks"] for s in report["bursts"]],
            [-197999, 741241, -1214999],
        )

    def test_extra_edge(self):
        # A sub-symbol pulse that a center-only sampler could miss.
        r = copy.deepcopy(self.raw)
        a = r["tx"][0][0]
        r["tx"][1:1] = [[a + 6, 1], [a + 12, 0]]
        with self.assertRaisesRegex(ValueError, "within a bit"):
            d.frame(r, self.reference, True)

    def test_truncated(self):
        for side in ("tx", "rx"):
            r = copy.deepcopy(self.raw)
            r[side].pop()
            with self.assertRaises(ValueError):
                d.frame(r, self.reference, True)

    def test_missing_duplicate_check(self):
        r = copy.deepcopy(self.raw)
        r["bus"][22][4] ^= 8
        with self.assertRaisesRegex(ValueError, "scan"):
            d.frame(r, self.reference, True)

    def test_solver_mutations(self):
        log = gzip.decompress((d.BASE / "proof.log.gz").read_bytes()).decode()
        formal.check(log)
        for target, replacement in [
            ("1986 \\violation", "1985 \\violation"),
            ("model found: FAIL!", "no model found: SUCCESS!"),
            (r"Import set-constraint: \mutation = 1'0", "change"),
        ]:
            self.assertIn(target, log)
            with self.assertRaises(ValueError):
                formal.check(log.replace(target, replacement, 1))

    def test_strict_bounds(self):
        low, high = d.limits()
        for j in range(10):
            self.assertLessEqual(j * high, 52 + 104 * j)
            self.assertLessEqual(53 + 104 * j, (j + 1) * low)
        self.assertEqual(9 * high, 988)
        self.assertEqual(10 * low, 989)
        with self.assertRaisesRegex(ValueError, "sample clock"):
            d.timing(1875000, 6000)


if __name__ == "__main__":
    unittest.main()
