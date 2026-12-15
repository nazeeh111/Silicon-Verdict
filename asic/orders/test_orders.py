import unittest

from . import population as p
from . import score


class Contracts(unittest.TestCase):
    def test_frames(self):
        for k, w in (("product", 16), ("filter", 8)):
            for n in (0, 1, w - 1, w, 79, 2498, (1 << w) * w * w - 1):
                q = p.stimulus(k, n)
                u, v, z = q[k]
                self.assertEqual(n, u * w * w + q[k + "_launch"] * w + q[k + "_bit"])
                self.assertEqual((u ^ v).bit_count(), 1)
                if k == "filter":
                    self.assertEqual(v, (37 * q["A"] + 45 * u) % 256)
                    self.assertEqual(z, (37 * q["A"] + 45 * v) % 256)
                else:
                    self.assertEqual(v, (u % 256) * (u // 256) ^ q["mask"])
                    self.assertEqual(z, (v % 256) * (v // 256) ^ q["mask"])
        self.assertEqual(len(set(p.distinct("filter"))), 16384)

    def test_ties(self):
        plan = {
            "leads": [-70, 40],
            "headroom": -71,
            "score": -71,
            "winner": 0,
            "last": 1,
            "lead": 1,
            "tie": True,
        }
        fixed = score.truth([[200, 180, 60, 90]] * 6, [50] * 6)
        exact = score.detail(plan, fixed)
        self.assertEqual(
            (exact["winner_opposite"], exact["lead_opposite"]), (True, False)
        )
        self.assertFalse(exact["lead_passes"])
        missing = score.detail(plan, None)
        also_missing = score.detail(dict(plan, leads=[40, -70], lead=0), None)
        result = score.aggregate([exact, missing, also_missing])
        self.assertEqual(
            result["lead_minus_original"], {"difference": -1, "bounds": [-2, 0]}
        )
        self.assertEqual(result["strict_both"], 0)
        self.assertEqual(result["unresolved"], 2)
        self.assertRaises(ValueError, score.detail, dict(plan, last=0), None)
        self.assertIsNone(score.aggregate([])["lead"]["mean_local_excess_fs"])

    def test_limit(self):
        data = [[210000, 230000, 260001, 280001]] * 6
        self.assertEqual(score.truth(data, [160000] * 6)["passes"], [False, False])
        self.assertEqual(score.truth(data, [159999] * 6)["passes"], [True, False])
        self.assertIsNone(
            score.truth(data[:5] + [[210000, 230000, None, 280001]], [159999] * 6)
        )
