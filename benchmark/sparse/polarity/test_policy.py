"""Decisions must be common to two predictors, including the case of map aliases."""

import unittest
from copy import deepcopy
from fractions import Fraction as Q

from ..fir.policy import pick
from . import evidence as E
from . import frame as F
from . import policy as P


class Gate(unittest.TestCase):
    def test_agreement_by_bytes(self):
        votes = {
            "mapped": {"chosen": "x-direct"},
            "filter": {"chosen": "x-digits"},
            "arithmetic": {"chosen": "x-weave"},
        }
        ids = {"x-direct": "a", "x-digits": "b", "x-weave": "b"}
        self.assertEqual(
            P.agreement(votes, ids),
            {"chosen": "x-digits", "same_map": True, "fallback": False},
        )
        ids["x-weave"] = "c"
        self.assertEqual(
            P.agreement(votes, ids),
            {"chosen": "x-direct", "same_map": False, "fallback": True},
        )
        ids["x-digits"] = "a"
        self.assertEqual(P.agreement(votes, ids)["chosen"], "x-direct")

    def test_losses_and_ties(self):
        self.assertEqual(
            pick({"p-folded": 7, "p-digits": 7, "p-direct": 7})["chosen"], "p-direct"
        )
        d = {"a": [0, 3, 2, 4, 0, 0], "b": [1, 3, -1, 4, 1, 0]}
        self.assertEqual(P.learn.loss(d), {"a": 3, "b": 1})
        with self.assertRaises(ValueError):
            P.learn.loss({"a": [0, 1, 2]})

    def test_relative_without_rounding(self):
        beta = [[Q(1, 6000)] * 6, [Q(1, 4000)] * 6]
        x = {"a-direct": (0, 5), "a-majority": (0, 4)}
        a = P.predictions(x, beta)
        self.assertEqual(a["a-majority"], [Q(-1, 4000000)] * 6)
        self.assertEqual(pick(P.learn.loss(a))["chosen"], "a-majority")
        self.assertEqual(
            a, P.predictions({k: (x + 80, y - 50) for k, (x, y) in x.items()}, beta)
        )

    def test_prior_and_number_of_tasks(self):
        meta, _, history = P.train()
        self.assertEqual(meta["sources"], [198, 640, 838])
        self.assertEqual(meta["tasks"], [32, 64, 96])
        self.assertFalse(set(history) & set(F.frozen()[0]["coefficients"]))

    def test_raw_receipt_integrity(self):
        doc = E.load("map-a")
        E.verify_mapping("map-a", doc)
        for alter in ("map", "source", "drop", "tools", "status", "manifest"):
            bad = deepcopy(doc)
            key = next(iter(bad["results"]))
            if alter in ("map", "source"):
                bad["results"][key][alter] = "0" * 64
            elif alter == "drop":
                bad["results"].pop(key)
            elif alter == "tools":
                bad["tools"]["tools"]["image"] = "unknown"
            elif alter == "status":
                bad["physical"] = True
            else:
                bad["receipt"]["manifest"]["head_sha"] = "a" * 40
            with self.subTest(case=alter), self.assertRaises(ValueError):
                E.verify_mapping("map-a", bad)


if __name__ == "__main__":
    unittest.main()
