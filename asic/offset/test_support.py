"""Independent finite population and interval checks for offset support."""

import json
import unittest
from itertools import product

from . import support as s


class Counts(unittest.TestCase):
    def test_every_endpoint(self):
        for first, bit in product((0, 1), range(8)):
            count = sum(
                (((21 * a + 25 * q) ^ (21 * (a ^ 1) + 25 * q)) >> bit) & 1
                for a in range(first, 256, 2)
                for q in range(256)
            )
            self.assertEqual(s.coverage(bit, False), count)
            self.assertEqual(s.coverage(bit, True), 32768)

    def test_results(self):
        result = s.inspect()
        self.assertEqual(result["summary"]["filter"]["robust"], 440)
        self.assertEqual(result["summary"]["filter"]["settled"], 502)
        self.assertEqual(result["summary"]["bypass"]["robust"], 990)
        self.assertEqual(result["summary"]["filter"]["together_settled"], 0)
        self.assertEqual(result["questions"]["earlier_113_separate_ps"], 5)
        self.assertEqual(result["questions"]["earlier_113_common_ps"], 6)
        self.assertEqual(
            result["calibration"]["separate_ps"], {"same": 263, "unresolved": 7}
        )
        self.assertEqual(
            result["calibration"]["common_ps"], {"same": 267, "unresolved": 3}
        )
        self.assertEqual(
            {v["bit7_robust"] for v in result["joint"] if v["view"] == "filter"}, {0}
        )

    def test_controls(self):
        fixture = {
            p.name: json.loads(p.read_bytes()) for p in s.BASE.glob("*-support.json")
        }
        a = fixture["offsetwide-tt-support.json"]["conditions"]["filter-rise"]
        node = a["rows"][7]["robust"]
        count = node["count"]
        node["count"] = 32769
        with self.assertRaisesRegex(ValueError, "support not nested"):
            s.assess(fixture)
        node["count"] = count
        a["taps"]["adjacent"][2]["common_ps"] = [-1000, -900]
        with self.assertRaisesRegex(ValueError, "different control paths"):
            s.assess(fixture)
        self.assertEqual(s.compare(-2, [0, 1]), "unresolved")
        self.assertEqual(s.compare(-2, [1, 2]), "opposite")


if __name__ == "__main__":
    unittest.main()
