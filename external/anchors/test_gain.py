"""Exercise exact boundary inclusion, data scope, and corrupt proof rejection."""

import json
import unittest
from copy import deepcopy
from fractions import Fraction as Q

from . import gain, verify_gain


class Gains(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((gain.DIR / "reissue.json").read_bytes())

    def test_boundaries(self):
        lo, hi = 0, 0
        for k, before, after in zip(
            self.data["reissue"]["crossings"], (0, 14, 16), (14, 16, 35), strict=True
        ):
            z = Q(k["factor"])
            lo, hi = k["signed_gain"]
            self.assertLess(gain.multiplier(Q(lo, 10**12)), z)
            self.assertGreater(gain.multiplier(Q(hi, 10**12)), z)
            self.assertEqual(len(gain.terms(z)[0]), before)
            self.assertEqual(len(gain.terms(z, right_limit=True)[0]), after)
            self.assertEqual(len(gain.terms(z + Q(1, 10**30))[0]), after)
            self.assertEqual(len(gain.terms(z - Q(1, 10**30))[0]), before)
        self.assertTrue(gain.row(gain.multiplier(Q(lo, 10**12)))["mean_delta"][0] > 0)
        self.assertTrue(gain.row(gain.multiplier(Q(hi, 10**12)))["mean_delta"][1] < 0)

    def test_perturb_both_or_only_score(self):
        z = gain.multiplier(Q(1, 1000))
        self.assertEqual(gain.row(z)["changed_choices"], [96, 47])
        self.assertEqual(gain.row(z, False)["changed_choices"], [0, 0])
        self.assertLess(gain.row(z)["mean_delta"][1], 0)
        self.assertGreater(gain.row(z, False)["mean_delta"][0], 0)
        self.assertEqual(gain.row(gain.multiplier(Q(-17, 10000)))["mean_delta"], [0, 0])

    def test_witness_mutations(self):
        for path, val in [
            (("physical_sv",), True),
            (("reissue", "crossings", 2, "index"), 12),
            (("reissue", "cells", 0, "active"), 1),
            (("reissue", "cells", 2, "direction"), -1),
            (("reissue", "cells", 1, "right_included"), [0, 0]),
            (("reissue", "plus_0.1_percent", "mean_delta"), [0, 0]),
            (("reissue", "plus_0.1_percent_fixed", "changed_choices"), [96, 47]),
            (("speed_minus_fit_fixed", "switched"), 0),
            (("scale",), "ppm"),
            (("input_sha256", "fit.csv"), "replaced"),
            (("all_rules", "pair"), [6, 9]),
            (("reissue", "radius_checked"), "1/10"),
            (("reissue", "anchor_counts", 1, 2), 3),
        ]:
            doc = deepcopy(self.data)
            sub = doc
            for key in path[:-1]:
                sub = sub[key]
            sub[path[-1]] = val
            with self.subTest(key=path), self.assertRaises(ValueError):
                verify_gain.check_gain(doc)


if __name__ == "__main__":
    unittest.main()
