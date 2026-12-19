import unittest
from copy import deepcopy
from fractions import Fraction

from . import issue, recount, selector
from .test_selector import fixture, row


class Recount(unittest.TestCase):
    def test_checker(self):
        board = issue.read()
        example = fixture(board)
        for group in example.values():
            for i, g in enumerate(group["results"].values()):
                sample = row(
                    97 + 3 * i,
                    12 - i % 5,
                    2 + i % 4,
                    1 + i % 2,
                    52 + i,
                    115 - i,
                    11 + i % 6,
                )
                sample["ideal"]["ideal"]["ff"] = {"period_fs": 3}
                if group["phase"] == "new":
                    del sample["layouts"]
                sample["source"] = g["source"]
                g.update(sample)
        plan = selector.freeze(board, example)
        a = recount.check(board, example, plan)
        self.assertTrue(a["disagreements"] > 0)
        self.assertEqual(a["predicted"], 261)
        for field in ("weights", "scores", "arm"):
            p = deepcopy(plan)
            item = p["tasks"]["add-17"]
            if field == "weights":
                p["model"]["folds"]["64"]["fits"]["1"][field][0] = "0/1"
            elif field == "scores":
                item[field]["default"] = "2"
            else:
                item[field] = "invalid"
            with self.assertRaises(ValueError):
                recount.check(board, example, p)

    def test_arithmetic(self):
        self.assertEqual(recount.det([[1, 2], [3, 4]]), -2)
        for i in (-7, -5, -1, 1, 3, 7):
            self.assertEqual(
                recount.nearest(Fraction(i, 2000000)), round(Fraction(i, 2))
            )
