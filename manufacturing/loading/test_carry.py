"""Antenna handling and independent passive controls."""

import unittest
from collections import Counter

from . import carry as c


class TestDiodes(unittest.TestCase):
    def test_polarity_and_multiplicity(self):
        expected = c.placed_diodes(
            {"ANTENNA_2": {"VDD": "VPWR", "VSS": "VGND", "A": "d"}}
        )
        mapping = {"d": "q", "VPWR": "VPWR", "VGND": "VGND"}
        _, observed = c.split(
            "X0 VGND q dantenna l=0.78u w=780n\nX1 q VPWR dpantenna l=1.34u w=1.05u"
        )
        c.check_diodes(expected, observed, mapping)
        for m in [
            Counter(),
            Counter(
                {
                    ("dantenna", 780, 780, "q", "VGND"): 1,
                    ("dpantenna", 1340, 1050, "q", "VPWR"): 1,
                }
            ),
            Counter(
                {
                    ("dantenna", 780, 780, "VGND", "q"): 2,
                    ("dpantenna", 1340, 1050, "q", "VPWR"): 1,
                }
            ),
        ]:
            with self.assertRaises(ValueError):
                c.check_diodes(expected, m, mapping)

    def test_rows(self):
        mos = "a b g d sg13_lv_nmos ad=2 pd=2 as=2 ps=2 w=1u l=1u"
        clean, d = c.split(
            "X0 " + mos + "\nX1 VGND g dantenna w=780n l=780n\nC0 a b 2\nX2 " + mos
        )
        self.assertEqual(sum(d.values()), 1)
        self.assertEqual(clean, "X0 " + mos + "\nC0 a b 2\nX1 " + mos)
        for wrong in ["X1 " + mos, "X0 VGND g dantenna w=780n l=780n m=2"]:
            with self.assertRaises(ValueError):
                c.split(wrong)

    def test_indirect_route(self):
        # Terminal a drives a floating node through 3 and that node sees 6.
        model = c.passive.project(
            {"a": "a"}, {"a", "b"}, {("a", "f"): 3, ("b", "f"): 6, ("a", "b"): 5}
        )
        record = c.passive.Passive(model).solve("a")
        exact = c.rational.reduce_network(model)["a"]
        self.assertEqual(exact, 7)
        self.assertLessEqual(record["floating"][0], exact)
        self.assertGreaterEqual(record["floating"][1], exact)


if __name__ == "__main__":
    unittest.main()
