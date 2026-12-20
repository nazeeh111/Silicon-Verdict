"""Exercise every nonempty three-class demand on three lanes."""

import itertools
import unittest
from copy import deepcopy

from . import hybrid as h
from . import verify_mixed as v


class TestMixed(unittest.TestCase):
    def test_capacity(self):
        classes = range(3)
        rows = [{i for i in classes if mask >> i & 1} for mask in range(1, 8)]
        for lanes in itertools.product(rows, repeat=3):
            pts = h.frontier(lanes)
            choices = rows + [set()]
            for cap, point in enumerate(pts):
                ideal = min(
                    len(s) for s in choices if all(len(row - s) <= cap for row in lanes)
                )
                self.assertEqual(point["broadcast"], ideal)

    def test_intercept_boundary(self):
        points = [
            {"cost": 20, "trials": 5},
            {"cost": 24, "trials": 3},
            {"cost": 35, "trials": 3},
        ]
        self.assertEqual(
            h.envelope(points),
            [{"index": 0, "min": 0, "max": 2}, {"index": 1, "min": 2, "max": None}],
        )
        points[1]["cost"] = 25
        self.assertEqual(h.envelope(points)[1]["min"], 3)

    def test_mutations(self):
        import json

        entries = json.loads(h.OUTPUT.read_bytes())["layouts"]
        case = entries["carryspan"]["analysis"]["rise"]
        lanes = [set(s) for s in case["lanes"]]
        v.certify(lanes, case)
        for field, value in [("prices", [0] * len(lanes)), ("chosen", []), ("cost", 0)]:
            bad = deepcopy(case)
            bad["frontier"][1][field] = value
            with self.assertRaises(ValueError):
                v.certify(lanes, bad)
        malformed = deepcopy(entries["carryspan"])
        b = malformed["transactions"][0]
        b["command_data"] = "00" + b["command_data"][2:]
        with self.assertRaisesRegex(ValueError, "addresses"):
            v.verify_case(("carryspan", malformed), h.stimulus.trials()["carryspan"])


if __name__ == "__main__":
    unittest.main()
