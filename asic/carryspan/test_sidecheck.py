"""Independent sign counts, corrupt populations and missing blocking pins."""

import unittest
from copy import deepcopy
from itertools import product

from . import sidecheck as s


class TestSideInputs(unittest.TestCase):
    def test_integers(self):
        for bit in range(7):
            two = 2 << bit
            for direction, initial in product(range(2), repeat=2):
                matches = sum(
                    s.consistent(a, b, bit, direction, initial)
                    for a, b in product(range(two), repeat=2)
                )
                self.assertEqual(matches, two)
        for direction, initial in product(range(2), repeat=2):
            mask = s.endpoint_mask(31, direction, initial)
            for a in (0, 0x80000000, 0xFFFFFFFF):
                self.assertTrue(s.consistent(a, a ^ mask, 31, direction, initial))
                for k in range(32):
                    self.assertFalse(
                        s.consistent(a, a ^ mask ^ (1 << k), 31, direction, initial)
                    )

    def test_real_arcs_without_a_blocker(self):
        seen = set()
        for report in s.records().values():
            for sign in report["signs"].values():
                for case in sign["details"]:
                    arc = case["new"]["arcs"][0]
                    if arc["kind"] in seen:
                        continue
                    seen.add(arc["kind"])
                    s.check_arc(arc)
                    known = next(k for k, v in arc["side"].items() if v is not None)
                    for wrong in (None, 1 - arc["side"][known]):
                        bad = deepcopy(arc)
                        bad["side"][known] = wrong
                        with self.assertRaises(ValueError):
                            s.check_arc(bad)
                    with self.assertRaises(ValueError):
                        s.check_arc(dict(arc, on_pin="A1"))
                    with self.assertRaises(ValueError):
                        s.check_arc(dict(arc, kind="sg13cmos5l_nor2_1"))
        self.assertEqual(len(seen), 3)

    def test_noncanonical_counts(self):
        for bad in (
            ["0", "0", "01"],
            [1, "0", "0"],
            ["1", "1", "0"],
            ["0", "0", "1"],
            [str(s.TOTAL + 1), "0", "0"],
        ):
            with self.assertRaises(ValueError):
                s.cardinality(bad)

    def test_wrong_counts_and_stripped_explanations(self):
        key = "carryspan-tt-cofactors.json"
        proof = s.records()[key]
        _, ref, timed = s.frame("span", "carryspan", "tt")
        obs = proof["signs"]["rise"]
        self.assertEqual(
            s.sign_check("span", ref, timed, "rise", obs)[1]["cofactor"], 2**32
        )
        altered = deepcopy(obs)
        altered["rows"][31][2][2] = "0"
        with self.assertRaises(ValueError):
            s.sign_check("span", ref, timed, "rise", altered)
        altered = deepcopy(obs)
        altered["joint"][2] = "0"
        with self.assertRaises(ValueError):
            s.sign_check("span", ref, timed, "rise", altered)
        altered = deepcopy(obs)
        altered["details"].append(deepcopy(obs["details"][0]))
        with self.assertRaises(ValueError):
            s.sign_check("span", ref, timed, "rise", altered)


if __name__ == "__main__":
    unittest.main()
