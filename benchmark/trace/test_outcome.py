"""Controls for the post-route analysis, on invented examples only."""

import unittest
from copy import deepcopy
from fractions import Fraction

from . import issue, outcome, selector
from .test_selector import fixture


class After(unittest.TestCase):
    def test_sampling(self):
        data = {}
        for j, s in enumerate(("a", "b", "c", "d", "e", "f")):
            for k in range(4):
                data[s + str(k)] = {
                    "eligible": True,
                    "family": s,
                    "change": str((k - 1) if j == 0 else 0),
                    "arm": "reference"
                    if k < 2
                    else ("stress" if k == 2 else "remainder"),
                }
        # Only the first operation varies. Among its six pairs,
        # the two-width totals are -1,0,1,1,2,3.
        a = outcome.uncertainty(data)
        self.assertEqual(a["samples"], 6**6)
        self.assertEqual(a["same"], 6**5)
        self.assertEqual(a["better"], 6**5)
        self.assertEqual(a["worse"], 4 * 6**5)
        self.assertEqual(a["at_observed"], 6**5)
        self.assertEqual(a["observed"], "-1/12")
        self.assertEqual(a["min"], a["p025"])
        self.assertEqual(a["max"], a["p975"])
        self.assertEqual(a["max"], "1/4")

    def test_ties(self):
        f = {"x": 0, "y": 0, "z": 1, "u": 1}
        g = {"x": 0, "y": 1, "z": 0, "u": 0}
        self.assertEqual(
            outcome.pairs(f, g),
            {"tie_both": 1, "tie_last": 2, "tie_first": 1, "opposite": 2, "same": 0},
        )

    def test_evidence_order(self):
        board = issue.read()
        inputs = fixture(board)
        plan = selector.freeze(board, inputs)
        key = "cin-53"
        original = inputs[key]
        proposal = plan["tasks"][key]
        group = board["tasks"][key]
        trial = deepcopy(original)
        cell = {
            "area_nm2": 10,
            "timing": {
                "tt": {"period_fs": 10, "hold_fs": 2, "limits": 0, "constrained": True}
            },
            "clean": False,
            "router_markers": 0,
            "antenna": 1,
        }
        for t in trial["results"].values():
            t["layouts"] = {"left": cell, "right": cell}
        expected = outcome.task(proposal, group, original, trial)
        self.assertEqual(expected["flagged"], sorted(trial["results"]))
        self.assertEqual(expected["oracle"], sorted(trial["results"]))
        trial["results"] = dict(reversed(list(trial["results"].items())))
        self.assertEqual(outcome.task(proposal, group, original, trial), expected)
        self.assertEqual(expected["decisions"]["fitted"]["program"], "default")

    def test_all_decisions(self):
        board = issue.read()
        inputs = fixture(board)
        pred = selector.freeze(board, inputs)
        layout = {
            "area_nm2": 100,
            "timing": {
                "tt": {"period_fs": 10, "hold_fs": 1, "limits": 0, "constrained": True}
            },
            "clean": True,
            "router_markers": 0,
            "antenna": 0,
        }
        late = {}
        for label, record in inputs.items():
            if record["phase"] == "new":
                target = late[label] = deepcopy(record)
            else:
                target = record
            for method, sample in target["results"].items():
                sample["layouts"] = {
                    side: deepcopy(layout) for side in ("left", "right")
                }
                if method == "neural":
                    sample["layouts"]["left"]["area_nm2"] = 90
                    sample["layouts"]["right"]["area_nm2"] = 99
                if label == "add-17" and method == "default":
                    sample["layouts"]["left"].update(antenna=1, clean=False)
        report = outcome.outcomes(board, inputs, pred, late)
        self.assertTrue(report["prior_selected"]["strict_transfer"])
        arm = report["arms"]["reference"]
        self.assertEqual(arm["eligible"]["size"], 11)
        self.assertFalse(arm["complete"])
        self.assertEqual(arm["all"]["size"], 12)
        self.assertEqual(arm["all"]["tied"], 12)
        self.assertEqual(
            Fraction(arm["all"]["policy"]["default"]["mean"]), Fraction(1, 99)
        )
        self.assertEqual(arm["all"]["policy"]["default"]["failed_checks"], 1)
        self.assertEqual(report["uncertainty"]["same"], 46656)
        self.assertFalse(report["uncertainty"]["all_eligible"])
        late["add-17"]["results"]["default"]["ideal"]["depth"] += 1
        with self.assertRaisesRegex(ValueError, "changed pre-route design"):
            outcome.outcomes(board, inputs, pred, late)
