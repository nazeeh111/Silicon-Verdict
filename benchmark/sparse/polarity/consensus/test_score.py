"""Real prior table controls plus explicit counterexamples for the new endpoints."""

import json
import unittest
import zlib
from copy import deepcopy
from unittest.mock import patch

from .. import audit as independent
from . import admit, predict, score
from .decision import ORDERS, SELECTORS


class Scores(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = predict.HERE.parent / "remaining"
        cls.frozen = json.loads(predict.TARGET.read_bytes())
        cls.maps = independent.report(folder, "abc")
        cls.old = json.loads(
            zlib.decompress((folder / "records/a.json.z").read_bytes())
        )["results"]
        cls.original = json.loads((folder / "decisions.json").read_bytes())["cases"][
            "p2v2"
        ]

    def test_absence_cannot_earn_credit(self):
        with patch.object(admit, "INDEX", predict.LOCK):
            report, files = score.analyze(self.frozen, self.maps, {})
        self.assertEqual(report["primary"], "withheld")
        self.assertEqual(report["confirmed"], 0)
        self.assertEqual(report["rules"]["all"]["mapped"], {"complete": 0})
        self.assertIsNone(report["primary_bounds_quarter_fs"])
        self.assertIsNone(report["revisited"]["pooled_tasks"])
        self.assertEqual(files["sensitivity.json"], b"{}\n")
        for r in ORDERS:
            summary = report["pair_search"]["all"][r]
            self.assertEqual((summary["pairs"], summary["scored"]), (111, 0))

    def test_real_table_and_disqualification(self):
        # Feed one previous routed table with two already known choices to
        # the scoring function. No synthetic value enters a published result.
        old = self.original
        case = {
            "jobs": old["jobs"],
            "maps": predict.by_method(old["maps"]),
            "votes": {k: {"chosen": "digits", "ties": ["digits"]} for k in SELECTORS},
        }
        case["votes"]["scenarios"] = {"chosen": "contract", "ties": ["contract"]}
        data = {k: self.old[k] for k in case["jobs"]}
        row, periods, bound = score.evaluate("p2v2", case, self.maps, data)
        self.assertEqual(row["scenarios_reduction_fs"], -179373)
        self.assertEqual(len(periods), 10)
        self.assertEqual(bound["endpoints"]["0"], [-179373 * 4] * 2)
        invalid = deepcopy(data)
        invalid["p2v2-majority"]["issues"].append("synthetic")
        incomplete, _, sensitivity = score.evaluate("p2v2", case, self.maps, invalid)
        self.assertEqual(incomplete["state"], "disqualified")
        self.assertIsNone(incomplete["mapped_fs"])
        self.assertIsNone(sensitivity)
        del invalid["p2v2-majority"]
        missing, _, sensitivity = score.evaluate("p2v2", case, self.maps, invalid)
        self.assertEqual(missing["state"], "missing")
        self.assertIsNone(missing["scenarios_reduction_fs"])
        self.assertIsNone(sensitivity)

    def test_strict_margins(self):
        q = {
            "task": "t",
            "first": "a",
            "second": "b",
            "opposed": 0,
            "predicted_reversals": 5,
            "margin_fs": 50000,
            **{k: 1 for k in ORDERS},
        }
        a = {
            "job": "t-a",
            "first": "t-a",
            "mapped_fs": 1,
            "tt_left_fs": 2,
            "tt_right_fs": 50002,
        }
        b = {
            "job": "t-b",
            "first": "t-b",
            "mapped_fs": 50001,
            "tt_left_fs": 1,
            "tt_right_fs": 1,
        }
        (pair,) = score.compare([q], [a, b], {"t"})
        self.assertEqual((pair["reversal"], pair["large_reversal"]), (1, 0))
        q["margin_fs"] += 1
        b["mapped_fs"] += 1
        self.assertEqual(score.compare([q], [a, b], {"t"})[0]["large_reversal"], 1)
        b["tt_right_fs"] = a["tt_right_fs"]
        (tie,) = score.compare([q], [a, b], {"t"})
        self.assertEqual((tie["tie"], tie["reversal"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
