"""Mutation tests for signed, strict and joint fixed-period decisions."""

import copy
import json
import unittest
from decimal import Decimal

from . import intervals, precision, probe, pulse, registers, study


class Fixed(unittest.TestCase):
    def test_guard_is_strict_on_each_side(self):
        e = {"lower_fs": 1082000, "upper_fs": 1086000, "hold_fs": 82469}
        self.assertEqual(intervals.fixed(e, 2168000)["margin_twice_fs"], 4000)
        for k in (2164000, 2172000):
            self.assertFalse(intervals.fixed(e, k)["pass"])
        for k in (2164001, 2171999):
            self.assertEqual(intervals.fixed(e, k)["margin_twice_fs"], 1)
        self.assertFalse(intervals.fixed({**e, "hold_fs": 0}, 2168000)["pass"])

    def test_cross_model_closure(self):
        # Both individual intervals are open. Their intersection is empty.
        def view(new, old):
            return {
                c: [[new, new]] * 2 + [[old, old]] * 2 + [[2000, 2000]]
                for c in intervals.CORNERS
            }

        floor = dict.fromkeys(intervals.CORNERS, 5000)
        hold = dict.fromkeys(intervals.CORNERS, 50001)
        sdf = view(4000, 200000)
        a, b = view(10000, 70000), view(20000, 80000)
        for t in (a, b):
            self.assertTrue(
                intervals.edges(sdf, {"t": t}, floor, hold, "direct")["ff"]["eligible"]
            )
        both = intervals.edges(sdf, {"a": a, "b": b}, floor, hold, "direct")
        self.assertEqual(both["ss"]["lower_fs"], both["ss"]["upper_fs"])
        self.assertFalse(both["ss"]["eligible"])

    def test_precision_at_decade(self):
        a, b = precision.cell(Decimal("1.000e-8"), 4)
        self.assertEqual(a, Decimal("9.9995e-9"))
        self.assertEqual(b, Decimal("1.0005e-8"))
        self.assertEqual(
            precision.rounding(Decimal("1.000e-8"), Decimal("9.99949999e-9")),
            (False, False),
        )
        self.assertEqual(
            precision.rounding(Decimal("1.000e-8"), Decimal("9.99950000e-9")),
            (True, True),
        )
        self.assertEqual(
            precision.rounding(Decimal("1.000e-8"), Decimal("1.00049000e-8")),
            (True, True),
        )
        for bad in ("NaN", "0.000", "-1.000", "1.00"):
            with self.assertRaises(ValueError):
                precision.cell(Decimal(bad), 4)

    def test_signed_path(self):
        first = {k: (Decimal(3), (("A", "^"),)) for k in range(4800)}
        second = {**first, 3: (Decimal(3), (("A", "v"),))}
        result = registers.movement(second, first)
        self.assertEqual((result["changed_paths"], result["changed_slacks"]), (1, 0))
        del second[0]
        with self.assertRaises(ValueError):
            registers.movement(second, first)

    def test_limiting_pulse(self):
        examples = json.loads((study.ROOT / "pulses.json").read_bytes())
        self.assertEqual(len(examples), 9)
        for report in examples.values():
            self.assertTrue(pulse.valid(report.encode()))
        txt = examples["nominal/ff"]
        for malformed in (
            "slack (MET)",
            "0.000000 slack (MET)",
            txt + txt,
            txt.replace("9.904432", "0.000000"),
            txt.replace("10.000587", "0.096155"),
            txt.replace("arrival time", "arrival"),
            txt.replace("0.096155", "-0.096155"),
            txt.replace("_3807_", "_3809_", 1),
        ):
            self.assertNotEqual(txt, malformed)
            self.assertFalse(pulse.valid(malformed.encode()))

    def test_retained_summary_mutations(self):
        data = json.loads(study.RESULT.read_bytes())
        execution = json.loads((study.ROOT / "execution.json").read_bytes())
        for fault in ("signed", "warning", "minimum", "equality", "digest", "roster"):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                wrong = copy.deepcopy(data)
                trial = wrong["registers"]["default"]
                gate = trial["controls"]["ff"]
                if fault == "signed":
                    trial["signed"] = {"missing": 690}
                elif fault == "warning":
                    gate["warnings"] = ["injected warning"]
                elif fault in {"minimum", "equality"}:
                    gate["paths"]["held_min.json"]["minimum_fs"] = (
                        "-1" if fault == "minimum" else "0"
                    )
                elif fault == "digest":
                    gate["diagnostic_sha256"]["pulse.rpt"] = "0" * 64
                else:
                    trial["limits"]["other"] = None
                study.crosscheck(wrong, execution)

    def test_locked_results(self):
        out = json.loads(study.RESULT.read_bytes())
        exe = json.loads((study.ROOT / "execution.json").read_bytes())
        self.assertEqual(study.digest(study.RESULT.read_bytes()), study.SHA)
        self.assertEqual(set(out["registers"]), set(probe.TREATMENTS))
        study.crosscheck(out, exe)
        for fault in ("missing", "mutated", "timing", "physical", "rollup"):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                wrong = copy.deepcopy(out)
                if fault == "missing":
                    del wrong["registers"]["scaled"]
                elif fault == "mutated":
                    wrong["decisions"]["common"]["fixed"]["stored/ff"][
                        "margin_twice_fs"
                    ] += 1
                elif fault == "timing":
                    wrong["registers"]["default"]["hold_fs"]["ff"] = 25000
                elif fault == "physical":
                    wrong["physical"] = True
                else:
                    wrong["decisions"]["scaled"]["success_of_6"] = 6
                study.crosscheck(wrong, exe)


if __name__ == "__main__":
    unittest.main()
