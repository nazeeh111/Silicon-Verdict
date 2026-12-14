"""Alter posted inference decisions in memory. Nothing is generated in tests."""

import copy
import json
import unittest
from collections import Counter

import digits
import responses


class Record(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trace = json.loads(digits.TRACE.read_bytes())
        cls.first = cls.trace["calls"][0]

    def test_full_context(self):
        letters = Counter()
        margins = []
        for call in self.trace["calls"]:
            score = responses.choices(call)
            margins.append(score["margin"])
            for rotated in call["trace"]:
                logits = digits.score(rotated["response"])
                letters["ABCD"[logits.index(max(logits))]] += 1
        self.assertEqual(letters, {"A": 458, "B": 1, "C": 6, "D": 151})
        self.assertEqual(len(margins), 154)
        self.assertEqual(sum(int(c["unanimous"]) for c in self.trace["calls"]), 10)
        self.assertEqual(len(self.trace["steps"]), 32)

    def test_response_column_swap(self):
        trial = copy.deepcopy(self.first)
        row = trial["trace"][1]
        row["response"] = row["response"].replace(" 32 ", " 33 ")
        self.assertRaisesRegex(ValueError, "token IDs", responses.choices, trial)

    def test_reused_rotation(self):
        trial = copy.deepcopy(self.first)
        trial["trace"][1] = trial["trace"][0]
        self.assertRaisesRegex(ValueError, "incorrect offer", responses.choices, trial)

    def test_noncanonical_winner(self):
        trial = copy.deepcopy(self.first)
        trial["choice"] = (trial["choice"] + 1) % 4
        self.assertRaisesRegex(ValueError, "digit vote", responses.choices, trial)

    def test_modified_lower_digits(self):
        trial = copy.deepcopy(self.trace)
        row = trial["calls"][-1]["trace"][2]
        row["prompt"] = row["prompt"].replace("Lower digits", "Ignored digits")
        frame = json.loads(digits.SCHEDULE.read_bytes())
        self.assertRaisesRegex(
            ValueError, "changed token log", digits.verify, frame, trial
        )


if __name__ == "__main__":
    unittest.main()
