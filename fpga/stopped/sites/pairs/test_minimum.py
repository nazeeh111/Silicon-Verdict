"""Exercise the exact witnesses and fail closed outside the response alphabet."""

import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from . import decode, fit, minimum, prefix


class Boundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.images = {k: minimum.Image(k) for k in minimum.IMAGES}
        cls.book = prefix.book()
        cls.report = minimum.record()

    def test_identical_truncation_is_not_evidence(self):
        load = Path.read_bytes

        def truncated(path):
            payload = load(path)
            if path.name == "four.csv":
                return b"".join(payload.splitlines(keepends=True)[:-1])
            return payload

        with patch.object(Path, "read_bytes", truncated):
            self.assertRaisesRegex(
                ValueError,
                "changed transfer/four.csv",
                minimum.compare,
                self.images,
                self.report,
                minimum.DIR / "transfer",
            )

    def test_changed_join(self):
        prefix.first_join(self.book, self.images)
        prefix.exception(self.book, self.images)
        broken = copy.deepcopy(self.book)
        points = broken["repeat"]
        points[0], points[4] = points[4], points[0]
        prefix.check(broken)  # The block as a set is identical.
        self.assertRaisesRegex(
            ValueError, "broken first join", prefix.first_join, broken, self.images
        )

    def test_power_of_two_division_does_not_round_the_cost(self):
        self.assertEqual(self.report["fractional_minimum"], 4)
        self.assertEqual(self.report["objectives"]["diagnose"]["minimum"], 5)
        r = self.report["objectives"]["diagnose"]
        self.assertEqual(minimum.unresolved(self.images, r["inputs"], False), 0)
        for x in r["inputs"]:
            short = set(r["inputs"]) - {x}
            self.assertGreater(minimum.unresolved(self.images, sorted(short), False), 0)
        # Distinct addresses are essential, even if a response value repeats.
        self.assertRaises(ValueError, minimum.counts, self.images, [19, 19], True)
        self.assertRaises(ValueError, fit.histogram, {3: 1}, [0, 0])
        self.assertRaises(ValueError, minimum.pattern, self.images, ["four", 0, 42])
        self.assertRaises(ValueError, minimum.pattern, self.images, ["four", 0, 0])
        self.assertRaises(
            ValueError, minimum.pattern, self.images, ["exchange4", 2, 3], True
        )

    def test_half_weights_and_small_covers(self):
        for i in (1, 2, 3):
            probes = decode.schedule(i)
            for name, im in self.images.items():
                table = im.words(probes)
                self.assertEqual(len(table), len(set(table)))
                if i > 1:
                    for j in range(len(probes)):
                        rows = im.words(probes[:j] + probes[j + 1 :])
                        self.assertEqual(len(rows), len(set(rows)), (name, i, j))
        for v in (True, 0, "3", 4):
            self.assertRaises(ValueError, decode.schedule, v)

    def test_direct_program_costs(self):
        for key, det, diag in [("diagnose", 4, 5), ("detect", 3, 6)]:
            stream = list(prefix.rows(self.book, key, 32768))
            self.assertEqual(len({q[1] for q in stream}), 32768)
            for n, j, a, q, detect, distance in stream:
                self.assertEqual((a + 256 * q, detect), (j, int(n >= det)))
                self.assertEqual(distance, n // 4 if n >= 8 else int(n >= diag))
            for n in (det - 1, det, 5, 6):
                seq = [r[1] for r in stream[:n]]
                self.assertEqual(
                    minimum.unresolved(self.images, seq, True) == 0, n >= det
                )
                self.assertEqual(
                    minimum.unresolved(self.images, seq, False) == 0, n >= diag
                )
            for amount in (-1, True, 32769):
                with self.assertRaises(ValueError):
                    list(prefix.rows(self.book, key, amount))
        bad = copy.deepcopy(self.book)
        bad["repeat"][-1] = bad["repeat"][2]
        self.assertRaises(ValueError, prefix.check, bad)
        bad = copy.deepcopy(self.book)
        bad["approved"] = True
        self.assertRaises(ValueError, prefix.check, bad)

    def test_uncorrectable_does_not_suggest_hardware(self):
        for image in self.images.values():
            d = decode.Decoder(image, 3)
            self.assertEqual(d.analyze(d.export(None))["match"], "loss_budget")
            row = d.export(0)
            clean = d.analyze(row)
            self.assertFalse(clean["physical"])
            self.assertIn([], clean["compatible_sites"])
            self.assertGreater(len(clean["compatible_sites"]), 1)
            row["probes"][3]["observed"] = None
            self.assertEqual(d.analyze(row)["match"], "erased")
            row["probes"][4]["observed"] = None
            self.assertEqual(d.analyze(row)["representative"], 0)
            row["probes"][5]["observed"] = None
            self.assertEqual(d.analyze(row)["compatible_sites"], [])
            # Keep the beyond-budget counterexample visible as a wrong decode.
            r = json.loads(decode.OUT.read_bytes())[image.mode][-1][
                "double_fault_confusion"
            ]
            row = d.export(0)
            for line, value in zip(row["probes"], r["observed"], strict=True):
                line["observed"] = value
            wrong = d.analyze(row)
            self.assertNotEqual(wrong["representative"], r["original"])
            self.assertEqual(wrong["representative"], r["rival"])
            self.assertEqual(wrong["match"], "corrected")
            self.assertEqual(wrong["decision"], "HOLD")

    def test_malformed_inputs_and_corrected_symbol(self):
        d = decode.Decoder(self.images["four"], 3)
        row = d.export(0)
        for key, x in (
            ("observed", "0" * 14),
            ("observed", "0x0123456789abcdef"),
            ("q", False),
            ("a", True),
            ("unknown", None),
        ):
            bad = copy.deepcopy(row)
            bad["probes"][0][key] = x
            self.assertRaises(ValueError, d.analyze, bad)
        self.assertRaises(ValueError, d.analyze, {**row, "mode": "exchange4"})
        self.assertRaises(ValueError, d.analyze, {**row, "probes": row["probes"][::-1]})
        self.assertRaises(ValueError, d.analyze, {**row, "probes": row["probes"][:-1]})
        self.assertRaises(ValueError, decode.unique, [("a", 1), ("a", 2)])
        row["probes"][0]["observed"] = "0011223344556677"
        self.assertEqual(d.analyze(row)["match"], "corrected")
        row["probes"][4]["observed"] = "8899aabbccddeeff"
        self.assertEqual(d.analyze(row)["match"], "outside_model")
        self.assertIsNone(d.analyze(row)["representative"])


if __name__ == "__main__":
    unittest.main()
