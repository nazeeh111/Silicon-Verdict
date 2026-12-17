"""Synthetic acceptance and rejection cases for the second voltage reader."""

import unittest
from copy import deepcopy

from characterization.carrier import matrix, startup
from manufacturing.records import digest, formatted

from . import decks, independent, readout, test_readout, verify


class SecondReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.cols, cls.row = test_readout.control()
        cls.case = readout.read(cls.data, cls.cols, cls.row)
        cls.case.update(
            source=cls.row,
            rows=len(cls.data),
            diagnostics={
                "messages": [matrix.SELECTED],
                "sequence": [
                    matrix.SELECTED,
                    startup.START,
                    startup.SUCCESS,
                    *startup.TAIL,
                ],
            },
        )

    def test_workflow_guard(self):
        # Git object checks run during raw replay. Compact and exported trees
        # may have no git history. Check the two allowed wrapper identities.
        self.assertNotEqual(verify.CORNERS, verify.WORKFLOW)
        self.assertEqual(len(verify.SOURCES), 25)
        with self.assertRaisesRegex(ValueError, "registered wrapper"):
            verify.check_flow(b"substituted", b"substituted")

    def test_all_scheduled_images(self):
        jobs = decks.read()["jobs"]
        self.assertEqual(len(verify.batches()), 20)
        self.assertEqual(len(jobs), 100)
        for row in jobs.values():
            self.assertEqual(independent.expected(row), readout.oracle(row))
            self.assertEqual(
                independent.times(row), tuple(v for k, v in readout.times(row))
            )

    def test_checks_printed_levels(self):
        self.assertEqual(independent.compact(self.row, self.case), 0)
        for effect in (
            "time",
            "amplitude",
            "bin",
            "veto",
            "control",
            "order",
            "edge",
            "clock",
            "head",
            "rail",
            "startup",
        ):
            case = deepcopy(self.case)
            s = case["samples"][1]
            if effect == "time":
                s["neighbors_fs"][1] += 14000
            if effect == "amplitude":
                s["samples_ppm"][7][0] = 511111
            if effect == "bin":
                s["states"][7] = True
            if effect == "veto":
                case["valid"] = False
            if effect == "control":
                case["settled"][24] ^= 1
            if effect == "order":
                case["samples"].reverse()
            if effect == "edge":
                case["edges"]["clk"]["down_fs"][0] += 1
            if effect == "clock":
                case["edges"]["87_CLK"]["up_fs"].pop(1)
            if effect == "head":
                case["source"]["trial"] = "sham"
            if effect == "rail":
                case["rail_aJ"] = True
            if effect == "startup":
                case["diagnostics"]["sequence"].pop()
            case["clocks_sha256"] = digest(formatted(case["edges"]))
            with self.subTest(attack=effect), self.assertRaises(ValueError):
                independent.compact(self.row, case)
        self.assertEqual(independent.infer([199999, 200000, 200000]), "boundary")
        self.assertEqual(independent.infer([100000, 650000, 100000]), None)
        self.assertEqual(independent.infer([900000, 890000, 970000]), 1)

    def test_independent_integral(self):
        independent.raw_audit(self.data, self.cols, self.row, self.case)
        self.assertEqual(self.case["rail_aJ"], 9900000)
        for delta in (-1, 1, 9900000):
            with self.assertRaisesRegex(ValueError, "supply"):
                independent.raw_audit(
                    self.data,
                    self.cols,
                    self.row,
                    dict(self.case, rail_aJ=self.case["rail_aJ"] + delta),
                )
        case = deepcopy(self.case)
        case["samples"][7]["states"][74] ^= 1
        with self.assertRaisesRegex(ValueError, "decimal"):
            independent.raw_audit(self.data, self.cols, self.row, case)

    def test_scope_of_disagreement(self):
        for j in (3, 26, 51, 53, 112):
            for resolution in ("both", "one", "drift"):
                recs = {q: deepcopy(self.case) for q in decks.QUALITY}
                for q, rec in recs.items():
                    if q == "base" and resolution != "both":
                        continue
                    for sample in rec["samples"][
                        -(1 if resolution == "drift" else 3) :
                    ]:
                        sample["states"][j] ^= 1
                    rec.update(
                        readout.classify(
                            [s["states"] for s in rec["samples"]],
                            rec["edges"],
                            self.row,
                        )
                    )
                ref = independent.consensus(self.row, recs)
                self.assertEqual(readout.combine(recs, self.row), ref)
                lane = ref["lanes"][0]
                if j in (51, 53):
                    self.assertEqual(
                        lane["byte_pass"], False if resolution == "both" else None
                    )
                    self.assertEqual(
                        lane["bit_pass"], lane["byte_pass"] if j == 51 else True
                    )
                    self.assertTrue(all(x["byte_pass"] for x in ref["lanes"][1:]))
                else:
                    self.assertFalse(ref["valid"])
                    self.assertTrue(
                        all(
                            x["bit_pass"] is x["byte_pass"] is None
                            for x in ref["lanes"]
                        )
                    )
