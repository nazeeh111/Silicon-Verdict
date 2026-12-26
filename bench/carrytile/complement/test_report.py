"""Check the gate evidence against disjoint controls and the earlier commitments."""

import csv
import io
import json
import unittest
import zlib
from collections import Counter
from copy import deepcopy

from manufacturing.records import digest

from . import archive as A
from . import design, report
from . import routes as R
from . import vectors as V


class Captures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = design.load()
        cls.stored = json.loads((A.DIR / "results.json").read_bytes())
        cls.mode, cls.doc, cls.basis, cls.normal, cls.fault = next(
            A.captures(R.TRANSFER)
        )

    def test_corrupt(self):
        masks = V.streams()["masks.hex"].splitlines()
        first = next(j for j, m in enumerate(masks) if int(m, 16))
        self.assertEqual(first % 2, 1)
        for index in (0, 53, 54, 107):
            wrong = bytearray(self.fault)
            wrong[index] ^= 1
            with self.assertRaises(ValueError):
                report.readbacks(
                    self.normal, bytes(wrong), self.doc["banks"], self.table
                )
        for data in (
            self.normal[:-1],
            self.normal + b"x",
            bytes([self.normal[0] ^ 1]) + self.normal[1:],
        ):
            with self.assertRaises(ValueError):
                report.readbacks(data, self.fault, self.doc["banks"], self.table)

    def test_layout(self):
        for field in ("approved", "physical", "net", "freeze", "bench"):
            with self.assertRaises(ValueError):
                A.check_layout(
                    R.TRANSFER,
                    self.mode,
                    {**self.doc, field: True},
                    self.basis,
                    self.normal,
                    self.fault,
                )
        wrong = deepcopy(self.basis)
        wrong["table"]["tt-rise"][0][1] += 1
        with self.assertRaisesRegex(ValueError, "timing"):
            R.audit_basis(R.TRANSFER, self.mode, wrong)
        with self.assertRaises(ValueError):
            report.levels(["a"] * 791 + ["x"], 4)

    def test_coverage_from_words(self):
        raw = zlib.decompress((A.DIR / "maxima.csv.z").read_bytes())
        self.assertEqual(digest(raw), self.stored["maxima_sha256"])
        observed = Counter()
        masks = self.table["rows"]
        pairs = set()
        for r in csv.DictReader(io.StringIO(raw.decode())):
            group = r["group"]
            key = tuple(
                r[k]
                for k in (
                    "group",
                    "mode",
                    "corner",
                    "family",
                    "initial_carry",
                    "low_ones",
                    "lane",
                )
            )
            self.assertNotIn(key, pairs)
            pairs.add(key)
            setting = 33 * int(r["family"]) + int(r["low_ones"])
            shift = int(r["initial_carry"])
            mask = masks[setting]["masks"][shift]
            bits = list(map(int, r["bits"].split()))
            self.assertTrue(all(0 <= k <= min(31, int(r["low_ones"])) for k in bits))
            left = [k for k in bits if not (mask >> k) & 1]
            self.assertEqual(left, list(map(int, r["not_in_frozen_mask"].split())))
            observed[group, "missing"] += len(left)
            observed[group, "empty"] += int(not bits)
            observed[group, "nominations"] += len(bits)
        self.assertEqual(len(pairs), 9504)
        for group, expected in (
            (R.ORIGINAL, (0, 243, 6885)),
            (R.TRANSFER, (174, 90, 2286)),
        ):
            self.assertEqual(
                tuple(observed[group, k] for k in ("missing", "empty", "nominations")),
                expected,
            )
            self.assertEqual(
                self.stored["groups"][group]["totals"]["coverage"]["not_in_mask"],
                expected[0],
            )

    def test_visibility(self):
        outcomes, counts = report.readbacks(
            self.normal, self.fault, self.doc["banks"], self.table
        )
        self.assertEqual((counts["injections"], len(outcomes)), (5760, 2880))
        self.assertTrue(all(sum(v) == 1 for v in outcomes.values()))
        proof = json.loads(V.LOCK.read_bytes())["files"]
        for tag, raw in (("faults.bin", self.fault), ("banks.bin", self.normal)):
            self.assertEqual(digest(raw), proof[tag]["sha256"])
        self.assertEqual((counts["sum_first"], counts["sum_second"]), (732, 708))
        self.assertEqual((counts["copy_first"], counts["copy_second"]), (680, 760))

    def test_derivatives(self):
        # The same output value can hide changed side inputs.
        self.assertEqual(report.pins_between(0b0001, 0b0010, (3, 1, 4)), (True, True))
        self.assertEqual(report.pins_between(0b0101, 0b0010, (3, 1, 4)), (True, False))
        self.assertEqual(report.pins_between(0b0001, 0b0011, (3, 1, 4)), (False, True))


if __name__ == "__main__":
    unittest.main()
