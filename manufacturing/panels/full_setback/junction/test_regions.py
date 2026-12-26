"""Faults in the region evidence must invalidate the comparison."""

import unittest

from . import audit as a

EXAMPLE = (
    b"group 0 1 1 40000 40000 40000 1 40000 1 40000 84 84 284 284\nfinal 1 1 1 0 0\n"
)
READER = b"limit 84 84 284 284 1 40000 1 40000 1 40000\nend 1\n"
SAMPLE = {"islands": 1, "coverage_nm2": a.I.AREA + 1000000}
FILL = [(420, 420, 1420, 1420)]
TRIAL = b"pass 255 230 81 18 0 17 0 0\nfinal 1 1000000\n420 420 1420 1420\n"


class Regions(unittest.TestCase):
    def test_matched(self):
        result = a.reconcile(a.groups(EXAMPLE), READER, SAMPLE)
        self.assertEqual(result["tight_fill_nm2"], 1000000)
        self.assertEqual(result["tight_regions"], 1)
        self.assertEqual(result["unresolved_regions"], 0)

    def test_missing_or_repeated_row(self):
        good = a.groups(EXAMPLE)
        for bad in (
            b"end 0\n",
            READER + READER,
            READER.splitlines(keepends=True)[0] + READER,
            READER.splitlines(keepends=True)[0],
            READER.replace(b"end 1", b"end 2"),
        ):
            with self.subTest(reader=bad), self.assertRaises(ValueError):
                a.reconcile(good, bad, SAMPLE)

    def test_false_region_identity_or_area(self):
        good = a.groups(EXAMPLE)
        for wrong in [b"85 84 284 284", b"84 84 284 285"]:
            with self.assertRaisesRegex(ValueError, "independent"):
                a.reconcile(good, READER.replace(b"84 84 284 284", wrong), SAMPLE)
        for change in [b"40001", b"39999"]:
            with self.assertRaisesRegex(ValueError, "independent"):
                a.reconcile(good, READER.replace(b"40000", change, 1), SAMPLE)
        with self.assertRaisesRegex(ValueError, "census"):
            a.reconcile(good, READER, {**SAMPLE, "islands": 2})

    def test_changed_computation(self):
        for wrong in (
            EXAMPLE.replace(b"40000", b"39999", 1),
            EXAMPLE.replace(b"final 1", b"final 0"),
            EXAMPLE.replace(b"group", b"accept"),
            EXAMPLE + b"trailing\n",
        ):
            with self.assertRaises(ValueError):
                a.groups(wrong)
        for old, new in [
            (b"1000000,0\n", b"1000000,25\n"),
            (b",420,", b",419,"),
            (b",chain,", b",pass,"),
        ]:
            with self.assertRaises(ValueError):
                a.read_table(a.groups(EXAMPLE).replace(old, new))

    def test_pass(self):
        self.assertEqual(a.verify_pass(TRIAL, a.TRIALS[0], FILL)["attempts"], 17)
        for wrong in (
            TRIAL.replace(b"81 ", b"80 "),
            TRIAL.replace(b"17 ", b"0 "),
            TRIAL.replace(b"1420 1420", b"1425 1420"),
            TRIAL.replace(b"420 420", b"425 420"),
            TRIAL + b"0\n",
        ):
            with self.assertRaises(ValueError):
                a.verify_pass(wrong, a.TRIALS[0], FILL)

    def test_comparison(self):
        original = a.groups(EXAMPLE)
        larger = original.replace(
            b"1000000,chain,1000000,1000000,0", b"1000025,chain,1000025,1000025,25"
        )
        saved = a.comparison(original, larger)
        self.assertEqual(saved["newly_tight_ids"], [0])
        self.assertEqual(a.restore(original, saved), larger)
        with self.assertRaises(ValueError):
            a.comparison(larger, original)
        saved["newly_tight_ids"] = []
        with self.assertRaises(ValueError):
            a.restore(original, saved)

    def test_recorded_geometry(self):
        import json

        archived = json.loads(a.REPORT.read_bytes())
        ref = archived["reference"]
        summary = archived["geometry"]
        raw = a.TABLE.read_bytes()
        rows = a.read_table(raw)
        baseline = archived["comparison"]
        a.restore(raw, baseline)
        self.assertEqual(baseline["tight_regions"], 347)
        self.assertEqual(len(baseline["newly_tight_ids"]), 27)
        self.assertEqual(a.digest(raw), summary["regions_sha256"])
        self.assertEqual(
            sum(r[-1] for r in rows), summary["possible_improvement_upper_nm2"]
        )
        self.assertEqual(sum(r[-1] == 0 for r in rows), summary["tight_regions"])
        self.assertEqual(sum(r[5] for r in rows), ref["islands"])
        self.assertEqual(sum(r[6] for r in rows) + a.I.AREA, ref["coverage_nm2"])
        self.assertLess(ref["coverage_nm2"], a.I.TARGET)
        self.assertGreaterEqual(summary["ceiling_including_wires_nm2"], a.I.TARGET)
        self.assertFalse(summary["proves_infeasible"])
        self.assertFalse(
            archived["physical"] or archived["integrated"] or archived["approved"]
        )
        self.assertEqual(archived["decision"], "HOLD")
        self.assertEqual(archived["plan_sha256"], a.PLAN)
        self.assertEqual(archived["frame_sha256"], a.FRAME)
        self.assertEqual(
            archived["sources"],
            {s: a.digest((a.ROOT / s).read_bytes()) for s in a.SOURCES},
        )
