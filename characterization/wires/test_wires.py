"""Input controls for the timing sensitivity study, including all frozen paths."""

import unittest
from copy import deepcopy

from manufacturing.comparison import CORNERS

from .run import PIN, panel, scores
from .spef import CASES, NOMINAL, transform

TOY = b"""*T_UNIT 1 NS
*C_UNIT 1 PF
*R_UNIT 1 OHM
*NAME_MAP
*2 n
*4 q
*D_NET *2 0.5
*CONN
*CAP
1 *2:1 0.2
2 *2:1 *4:1 0.3
*RES
1 *2:1 *2:2 100
*END
*D_NET *4 0.700001
*CONN
*CAP
1 *4:1 0.4
2 *4:1 *2:1 0.3
*RES
1 *4:1 *4:2 200
*END
"""


class Wires(unittest.TestCase):
    def test_grid(self):
        self.assertEqual(len(set(CASES)), 11)
        self.assertEqual(transform(TOY, NOMINAL)[0], TOY)
        result, counts = transform(TOY, (10, 9, 11))
        self.assertIn(b"*D_NET *2 0.51\n", result)
        self.assertIn(b"*D_NET *4 0.690001\n", result)
        self.assertEqual(result.count(b" 0.33\n"), 2)
        self.assertEqual(counts["mutual_copies"], 2)
        result, _ = transform(TOY, (9, 10, 10))
        self.assertEqual(
            result, TOY.replace(b" 100\n", b" 90.0\n").replace(b" 200\n", b" 180.0\n")
        )

    def test_bad(self):
        for bad in (
            TOY.replace(b"1 PF", b"1 FF"),
            TOY.replace(b" 0.3\n", b" 0.2\n", 1),
            TOY.replace(b"*4:1 *2:1", b"*4:1 *2:2"),
            TOY.replace(b"0.5\n", b"0.7\n"),
            TOY.replace(b" 100\n", b" -30\n"),
            TOY.replace(b" 100\n", b" NaN\n"),
        ):
            with self.assertRaises(ValueError):
                transform(bad, NOMINAL)

    def test_nominal(self):
        passes = 0
        absent = 0
        for mode in PIN:
            d, sel, queue, prior = panel(mode)
            limits = {c: d["timing"][c]["reference_ceiling_fs"] for c in CORNERS}
            result = scores(sel, limits, prior, True)
            failed = scores(sel, limits, prior, False)
            for name, item in sel.items():
                r = result[name]
                if not item["available"]:
                    absent += 1
                    self.assertEqual(r, {"status": "unavailable"})
                    continue
                self.assertFalse(failed[name]["pass"])
                self.assertEqual(r["score_fs"], item["score_fs"])
                self.assertEqual(r["gap_fs"], item["gap_fs"])
                self.assertEqual(r["reference_fs"], item["control_gap_fs"])
                self.assertEqual(len(r["signed_gaps_fs"]), 6)
                self.assertEqual(r["pass"], item["clears_25ps"])
                passes += int(r["pass"])
            self.assertTrue(all(prior[k]["status"] == "exact" for k in queue))
        self.assertEqual((absent, passes), (8, 9))

    def test_boundary(self):
        _, s, _, reference = panel("area")
        item = s["add_search"]
        thresholds = {c: 0 for c in CORNERS}
        altered = deepcopy(reference)
        for i, lookup in enumerate(item["queries"]):
            for c in CORNERS:
                altered[lookup[c]]["required_fs"] = 70000 + (50000 if i < 2 else 0)
        self.assertFalse(scores(s, thresholds, altered, True)["add_search"]["pass"])
        for lookup in item["queries"][:2]:
            for c in CORNERS:
                altered[lookup[c]]["required_fs"] += 1
        self.assertTrue(scores(s, thresholds, altered, True)["add_search"]["pass"])
        altered[item["queries"][0]["tt"]]["status"] = "divergent"
        self.assertEqual(
            scores(s, thresholds, altered, True)["add_search"],
            {"status": "path mismatch"},
        )
