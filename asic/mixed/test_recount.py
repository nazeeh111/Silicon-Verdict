import copy
import csv
import unittest

from . import recount as r
from . import whole


class Alternative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = r.data(r.ROOT / "mixed", "result.json")
        cls.paths = r.data(r.ROOT / "mixed", "chains.json")
        cls.lock = r.data(r.HERE, "inputs.json")

    def test_cases(self):
        s, body = r.recount()
        rows = list(csv.DictReader(body.decode().splitlines()))
        self.assertEqual(len(rows), 120)
        self.assertEqual(sum(a["status"] == "unresolved" for a in rows), 15)
        swapped = s["layouts"]["swapped"]["families"]["product"]
        self.assertFalse(swapped["two_orders"])
        self.assertEqual(swapped["worst_loss_fs"], 62230)
        self.assertTrue(swapped["target_cross"])
        for item in s["layouts"].values():
            self.assertEqual(item["queries"], {"exact": 207})

    def test_no_extra_assumption(self):
        for claim in whole.p.CLAIMS:
            cmd = whole.solve(claim)
            self.assertNotIn("-set ", cmd)
            self.assertIn(f"-prove {claim} 0", cmd)
            self.assertEqual(cmd.count("\nsat "), 1)

    def test_keep_misses(self):
        for defect in (
            "endpoint",
            "silent",
            "drop",
            "cancel",
            "lane",
            "predicted",
            "device",
            "slack",
        ):
            z = copy.deepcopy(self.original)
            q = z["study"]["queries"]
            f = z["study"]["families"]["product"]
            if defect == "endpoint":
                z["timing"]["tt"]["tables"]["data_max"]["0"]["launch"] = 16
            if defect == "silent":
                q["target-0-tt"]["fs"] += 1
            if defect == "drop":
                q.pop("draw3-2-ss", None)
            if defect == "cancel":
                f["trials"].pop("draw0")
            if defect == "lane":
                f["replicas"][0].reverse()
            if defect == "predicted":
                f["held_prediction_match"] = False
            if defect == "device":
                z["physical"] = True
            if defect == "slack":
                z["timing"]["ss"]["tables"]["data_max"]["13"]["slack_fs"] -= 1
            with self.subTest(defect=defect):
                self.assertRaises(
                    ValueError, r.analyze, "mixed", z, self.paths, self.lock
                )

    def test_strict(self):
        check = r.score([100000, 100000, 150000, 150001], 1, 0)
        self.assertFalse(check["clear_paired"])
        self.assertTrue(check["clear_worst"])
        self.assertFalse(
            r.score([100000, 100001, 300000, 310000], 50000, 0)["clear_all"]
        )
