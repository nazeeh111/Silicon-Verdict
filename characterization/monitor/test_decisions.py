"""Stress the scoring rules on manufactured examples, independent of new observations."""

import csv
import io
import unittest
from copy import deepcopy
from itertools import product

from . import analysis, decks, verify
from . import decisions as d
from . import forecast as f


def artificial():
    table = {}
    for mode, index, part in verify.batches():
        tag = f.TAGS[f.IDS.index(index)]
        assignment = decks.read()["forecasts"]["assignments"][mode]
        probe = assignment["probes"][tag]
        responses = {}
        for t in f.BATCHES[part]:
            lanes = []
            for j, value in enumerate(probe["bit_predictions"]["nominal"][t]):
                z = probe["r"] ^ (0 if value else 1 << probe["bit"])
                lanes.append(
                    {
                        "lane": j + 6,
                        "bit_pass": value,
                        "byte_pass": value,
                        "observed": z,
                        "expected": probe["r"],
                        "selected_bit": z >> probe["bit"] & 1,
                    }
                )
            responses[t] = {
                "lanes": lanes,
                "valid": True,
                "veto": [{"controls": []}, {"controls": []}],
                "resolution_disagreements": [],
                "unresolved": [],
                "rail_aJ": [100, 120],
            }
        table[f"{mode}/{index}/{part}"] = {
            "assignment": mode,
            "probe": tag,
            "batch": part,
            "responses": responses,
            "evidence": "simulated_sequential_closure",
            "schedule": decks.LOCK,
            "physical": False,
            "approved": False,
        }
    return table


class Decisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.book = decks.read()["forecasts"]
        cls.example = artificial()

    def setUp(self):
        self.inputs = deepcopy(self.example)
        self.data = analysis.projected(self.inputs)
        self.mode = f.MODES[0]
        self.tag = f.TAGS[-1]
        self.series = self.data[self.mode][self.tag]
        self.forecast = self.book["assignments"][self.mode]

    def test_simultaneous_prediction(self):
        scores = analysis.evaluate(self.data, self.book)
        self.assertIs(scores["physical"], False)
        for end in d.ENDPOINTS:
            summary = scores[end]["summary"]
            self.assertEqual(summary["exact"], 6)
            self.assertEqual(summary["held_out_errors"]["nominal"], [0, 0])
            self.assertEqual(summary["joint_pass_prediction"], "match")
            self.assertEqual(summary["grid"]["winner_change"], ["switch"])
            self.assertEqual(summary["grid"]["strict_reversals"], [3])
            self.assertEqual(summary["fixed_choice_excess_failures"]["nominal"], [0, 0])
        cells = list(
            csv.DictReader(io.StringIO(analysis.sheet(self.data, self.book).decode()))
        )
        self.assertEqual(len(cells), 400)
        self.assertEqual(sum(x["secondary_population"] == "True" for x in cells), 192)
        self.assertTrue(all(x["bit_pass"] == x["nominal"] for x in cells))

    def test_veto(self):
        self.series["guard"]["lanes"][3]["byte_pass"] = False
        self.series["low"]["lanes"][5]["bit_pass"] = False
        result = analysis.evaluate(self.data, self.book)
        table = result["bit"]["summary"]
        self.assertEqual((table["vetoed"], table["refuted"], table["exact"]), (3, 0, 3))
        self.assertEqual(table["joint_pass_prediction"], "unresolved")
        self.assertEqual(table["held_out_errors"]["nominal"], [0, 24])
        self.assertEqual(result["failed_guards"], [[self.mode, self.tag]])
        self.assertIsNone(result["sham"][self.mode][self.tag]["private_minus_sham_aJ"])

    def test_unavailable_and_wrong(self):
        i = self.forecast["roles"].index(self.forecast["predicted_order"][0])
        entry = self.series["low"]["lanes"][i]
        entry["byte_pass"] = False
        entry["bit_pass"] = None
        result = analysis.evaluate(self.data, self.book)
        self.assertEqual(result["bit"]["summary"]["unresolved"], 1)
        self.assertEqual(result["byte"]["summary"]["refuted"], 1)
        self.assertEqual(result["bit"]["summary"]["held_out_errors"]["nominal"], [0, 1])
        self.assertFalse(d.together([None, False]))
        self.assertIsNone(d.together([None, True]))
        self.assertEqual(d.label({"a": None, "b": True}, ["a"])["status"], "refuted")

    def test_monotonicity(self):
        i = self.forecast["roles"].index(self.forecast["predicted_order"][0])
        self.series["middle"]["lanes"][i]["bit_pass"] = False
        report = analysis.evaluate(self.data, self.book)["bit"]["summary"]
        self.assertEqual(report["joint_pass_prediction"], "refuted")
        self.assertEqual(report["grid"], {"status": "nonmonotonic"})
        for observations in product((True, False, None), repeat=3):
            completions = []
            for truth in product((False, True), repeat=3):
                if sorted(truth) == list(truth) and all(
                    x == y or x is None
                    for x, y in zip(observations, truth, strict=True)
                ):
                    completions.append(truth.count(False))
            self.assertEqual(
                d.grid(observations)["possible_first_pass"], sorted(completions)
            )

    def test_regret(self):
        options = ([0, 0], [0, 2], [1, 1], [1, 2], [2, 2])
        for bounds in product(options, repeat=4):
            limits = dict(zip(f.METHODS, bounds, strict=True))
            cases = list(product(*(range(a, b + 1) for a, b in bounds)))
            for i, name in enumerate(f.METHODS):
                costs = [trial[i] - min(trial) for trial in cases]
                self.assertEqual(d.excess(limits, name), [min(costs), max(costs)])

    def test_paired_missing(self):
        for left, right, obs in product(
            product((True, False), repeat=2),
            product((True, False), repeat=2),
            product((True, False, None), repeat=2),
        ):
            errors = []
            for labels in product(*([False, True] if z is None else [z] for z in obs)):
                errors.append(
                    sum(
                        int(a != y) - int(b != y)
                        for a, b, y in zip(right, left, labels, strict=True)
                    )
                )
            self.assertEqual(
                d.contrast(obs, left, right)["after_minus_before_errors"],
                [min(errors), max(errors)],
            )

    def test_inventory(self):
        first = next(iter(self.inputs))
        self.inputs[first]["physical"] = True
        with self.assertRaisesRegex(ValueError, "identity"):
            analysis.projected(self.inputs)
        del self.inputs[first]
        with self.assertRaisesRegex(ValueError, "inventory"):
            analysis.projected(self.inputs)

    def test_matched_difference(self):
        self.series["sham"]["rail_aJ"] = [88, 133]
        self.assertEqual(
            analysis.diagnostic(self.series)["private_minus_sham_aJ"], [12, -13]
        )
        self.series["sham"]["valid"] = False
        self.assertIsNone(analysis.diagnostic(self.series)["private_minus_sham_aJ"])
