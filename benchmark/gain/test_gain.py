"""Check selection ties, source identity, censoring and typical-period accounting."""

import copy
import unittest

import evaluate as e
from panel import c


class Gain(unittest.TestCase):
    def test_split(self):
        for x, y in c.FRAME.values():
            self.assertEqual(c.r.exact(c.split(x, y)), (x, y))

    def test_qualification(self):
        t = c.panel()[0]
        rows = {
            k: {
                "mapped_fs": (100 + i),
                "mapped_limits": 0,
                "target": 200 + i,
                "rtl": k,
                "ticks": 1,
                "depth": 2,
                "lut": 3,
                "route_ps": 4,
            }
            for i, k in enumerate(c.METHODS)
        }
        rows["signed"]["mapped_fs"] = 100
        plan = {
            k: {
                "partners": ["signed", "direct"],
                "mapped_fs": [100, 100],
                "select": "signed",
                "clear": "signed",
            }
            for k in e.SECOND
        }
        with e.panel.linked(c.load()):
            result = e.action(t, rows, plan)
            self.assertTrue(result["complete"])
            self.assertEqual(result["policies"]["pair_corrected"]["regret_pct"], 1)
            self.assertEqual(result["policies"]["mapped_fs"]["choice"], "direct")
            for name in ("candidate", "choice", "cost", "filter"):
                damaged = copy.deepcopy(plan)
                bad = damaged["prior"]
                if name == "candidate":
                    bad["partners"] = ["signed", "signed"]
                if name == "choice":
                    bad["select"] = "direct"
                if name == "filter":
                    bad["clear"] = "direct"
                if name == "cost":
                    bad["mapped_fs"][0] = 101
                with self.subTest(name=name):
                    self.assertRaises(ValueError, e.action, t, rows, damaged)
            rows["split"]["target"] = None
            partial = e.action(t, rows, plan)
            self.assertFalse(partial["complete"])
            self.assertIsNone(partial["policies"]["pair_corrected"]["regret_pct"])
            score = e.paired([partial, result], "analytic")
            self.assertIsNone(score["full_delta_pp"])
            self.assertEqual(score["ties"], 2)
            self.assertEqual(score["usable"], 1)

    def test_bad_prediction(self):
        sample = {
            "task": "control",
            "policies": {
                "pair_corrected": {"period_fs": 150, "rtl": "a"},
                "pair_analytic": {"period_fs": 100, "rtl": "b"},
            },
            "complete": True,
            "best_available_fs": 100,
        }
        q = e.paired([sample], "analytic")
        self.assertEqual(q["full_delta_pp"], 50)
        self.assertEqual(q["complete_tasks"]["sensitivity_95"], [50, 50])
        self.assertEqual(q["losses"], 1)
        self.assertEqual(q["changed_rtl"], 1)

    def test_identity(self):
        entries = c.training()
        self.assertEqual(len(entries), 442)
        self.assertFalse(set(c.FRAME) & {r["task"] for r in entries})
        self.assertTrue(all(r["source"] != r["signed"] for r in entries))
        model = c.load()
        for t in c.panel():
            partners = model["choices"][t]["partners"]
            self.assertEqual(set(partners), set(e.SECOND))
            self.assertEqual(partners["conventional"], "joint")


if __name__ == "__main__":
    unittest.main()
