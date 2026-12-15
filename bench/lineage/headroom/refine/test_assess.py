"""Do not infer numerical convergence from a subset of settings."""

import copy
import json
import unittest

from . import assess, records
from . import protocol as p


def fixture():
    return {
        k: {
            c: {
                "state": "qualified",
                "bits": p.forecast(c, k),
                "arrival_relative_ps": [150, 25, -57, -45],
                "faults": [],
                "strict": {"passes": True, "issues": [], "input": {"valid": True}},
            }
            for c in p.PERIODS
        }
        for k in p.ALL
    }


class Matrix(unittest.TestCase):
    def test_previous(self):
        pair = records.replay(only_old=True)
        self.assertEqual(set(pair), set(p.HISTORICAL))
        self.assertEqual(pair["step8loose"]["executed"]["bits"], [0, 0, 0, 1])
        self.assertEqual(pair["step4tight"]["executed"]["bits"], [0, 0, 1, 1])
        self.assertEqual(len(records.assignments()), 4)
        with self.assertRaises(ValueError):
            assess.summarize(pair)

    def test_treatment_is_not_an_observation(self):
        s = assess.summarize(fixture())
        self.assertEqual(s["executed"]["hits_of_four"], 4)
        self.assertEqual(s["executed"]["step"]["different"], 2)
        self.assertEqual(s["executed"]["tolerance"]["different"], 0)
        self.assertEqual(s["stored"]["step"]["different"], 0)
        for table in s.values():
            for key in p.HISTORICAL:
                self.assertIsNone(table["observations"][key]["hit"])

    def test_negative_controls(self):
        design = fixture()
        for setting in (None, False):
            broken = copy.deepcopy(design)
            q = broken["step4loose"]["executed"]
            if setting is None:
                q["bits"][2] ^= 1
            else:
                q["strict"]["input"]["valid"] = False
            z = assess.summarize(broken)["executed"]
            self.assertEqual(z["hits_of_four"], 3)
            self.assertEqual(z["refuted"], setting is None)
            self.assertEqual(z["step"]["withheld"], 0 if setting is None else 2)
            self.assertEqual(z["tolerance"]["withheld"], 0 if setting is None else 1)
            self.assertEqual(z["tolerance"]["different"], 1 if setting is None else 0)
        bad = copy.deepcopy(design)
        bad["step4loose"]["stored"]["arrival_relative_ps"][-1] = float("nan")
        with self.assertRaises(ValueError):
            assess.summarize(bad)
        del design["step2tight"]["stored"]
        with self.assertRaises(ValueError):
            assess.summarize(design)

    def test_label_swaps(self):
        docs = records.sources()
        doc, hist = docs
        code = "executed"
        setting = "step2tight"
        trial = doc["decks"][code + "/" + setting]
        fixed = hist["decks"][code + "/ss/h175"]
        original = json.loads((records.old.DEST / "ss/h175/executed.json").read_bytes())
        altered = copy.deepcopy(original)
        altered["model"].update(
            plan=p.PLAN,
            which=setting,
            condition=setting,
            step_ps=2,
            reltol="2e-5",
            development_deck=fixed["deck"],
        )
        self.assertEqual(
            records.digest(records.formatted(altered["model"])), trial["model"]
        )
        with self.assertRaises(ValueError):
            records.bind(code, setting, altered, docs)
        altered["record"]["input_sha256"] = trial["deck"]
        self.assertEqual(records.bind(code, setting, altered, docs), trial)
        for k in ("step4loose", "step8tight", "step2loose"):
            with self.assertRaises(ValueError):
                records.bind(code, k, altered, docs)


if __name__ == "__main__":
    unittest.main()
