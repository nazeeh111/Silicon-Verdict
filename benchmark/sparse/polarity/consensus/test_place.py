"""Preflight the actual nine placement cohorts without invoking the router."""

import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from .. import evidence
from ..remaining import place as previous
from . import place, predict


class Menus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.decision = json.loads(predict.TARGET.read_bytes())

    def test_split(self):
        groups = place.partition(self.decision)
        self.assertEqual(list(map(len, groups.values())), [40] * 8 + [50])
        earlier = previous.partition(json.loads(previous.predict.PRED.read_bytes()))
        old = set().union(*earlier.values())
        new = set().union(*groups.values())
        self.assertFalse(old & new)
        self.assertEqual(new | old, place.population.tasks()[1].keys())
        self.assertEqual(len(new) * 2, 740)
        self.assertEqual(
            sorted({k[:4] for k in groups["i"]}),
            ["p6v6", "p6v7", "p7v1", "p7v2", "p7v7"],
        )

    def test_wrong_job(self):
        swapped = deepcopy(self.decision)
        swapped["cases"]["p0v0"]["jobs"][0] = "p2v2-direct"
        with self.assertRaisesRegex(ValueError, "roster"):
            place.partition(swapped)
        swapped["cases"].pop("p0v0")
        with self.assertRaisesRegex(ValueError, "menu count"):
            place.partition(swapped)

    def test_lock(self):
        with (
            patch.object(place, "SEAL", "0" * 64),
            self.assertRaisesRegex(ValueError, "public"),
        ):
            place.load()
        for k in place.BATCHES:
            tools = evidence.prior_tools(k)
            row = place.identity(k, tools)
            self.assertEqual(row["prediction"], predict.sha(predict.LOCK))
            self.assertEqual(row["choices"], predict.sha(predict.TARGET))
            with self.assertRaisesRegex(ValueError, "wrong batch"):
                place.identity("z", tools)


if __name__ == "__main__":
    unittest.main()
