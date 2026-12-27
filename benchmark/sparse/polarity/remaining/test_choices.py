"""Reject missing observations, post-selection and accidental treatment of ties."""

import json
import unittest
import zlib
from copy import deepcopy
from fractions import Fraction as Q

from . import archive, audit, maps, predict
from . import population as P


class Choices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pred, cls.rows = predict.check()
        cls.cases = P.tasks()[0]["cases"]
        cls.weights = json.loads(predict.sample.FIT.read_bytes())["weights"]

    def test_panel_and_source_changes(self):
        self.assertEqual(
            len(audit.reconstruct(self.pred, self.rows, self.cases, self.weights)), 48
        )
        self.assertEqual(
            [len(self.pred["changed"][r]) for r in predict.RULES], [7, 3, 3, 0]
        )
        self.assertEqual(len(self.pred["required"]), 11)
        self.assertEqual(
            sum(len(set(t["maps"].values())) for t in self.pred["cases"].values()), 470
        )
        self.assertTrue(
            all(
                c["votes"]["agreement"]["chosen"] == c["votes"]["mapped"]["chosen"]
                for c in self.pred["cases"].values()
            )
        )

    def test_lost_or_replaced_task(self):
        forged = deepcopy(self.pred)
        forged["required"][-1] = "p0v0"
        with self.assertRaisesRegex(ValueError, "selection"):
            audit.reconstruct(forged, self.rows, self.cases, self.weights)
        del forged["cases"]["p1v0"]
        with self.assertRaisesRegex(ValueError, "complement"):
            audit.reconstruct(forged, self.rows, self.cases, self.weights)

    def test_pooled_tie_and_agreement(self):
        name = "p5v7"
        task = deepcopy(self.pred["cases"][name])
        coeff = {
            k: list(zip(*[list(map(Q, row)) for row in w], strict=True))
            for k, w in self.weights.items()
        }
        self.assertGreater(len(task["votes"]["pooled"]["ties"]), 1)
        task["votes"]["pooled"]["ties"].reverse()
        with self.assertRaisesRegex(ValueError, "ties"):
            audit.verify_case(name, task, self.rows, coeff)
        task = deepcopy(self.pred["cases"][name])
        task["votes"]["agreement"]["fallback"] = True
        with self.assertRaisesRegex(ValueError, "fallback"):
            audit.verify_case(name, task, self.rows, coeff)

    def test_choose_filter_name_on_identical_maps_only(self):
        votes = {
            r: {"chosen": j}
            for r, j in zip(("mapped", "arithmetic", "filter"), "abc", strict=True)
        }
        self.assertEqual(
            predict.policy.agreement(votes, {"a": 1, "b": 2, "c": 2})["chosen"], "c"
        )
        self.assertEqual(
            predict.policy.agreement(votes, {"a": 1, "b": 2, "c": 3})["chosen"], "a"
        )

    def test_binding_and_order(self):
        spec = maps.spec("map-a")
        raw = json.loads(zlib.decompress((archive.DEST / "map-a.json.z").read_bytes()))
        with self.assertRaisesRegex(ValueError, "source or time"):
            archive.verify(
                raw, **{**spec, "after": raw["receipt"]["manifest"]["created_at"]}
            )
        with self.assertRaisesRegex(ValueError, "evidence inventory"):
            archive.verify(raw, **{**spec, "queue": {}})
        raw["results"][next(iter(raw["results"]))]["ideal"]["period_fs"] += 1
        with self.assertRaisesRegex(ValueError, "evidence inventory"):
            archive.verify(raw, **spec)


if __name__ == "__main__":
    unittest.main()
