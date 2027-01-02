"""Do the supporting experiments still distinguish the proposed failure modes?"""

import unittest
from fractions import Fraction as F

from .cli import samples, verdict
from .electrical import netlist
from .inputs import inputs
from .results import read, summarize
from .switches import logic_tables, verify_first


class ChallengeTests(unittest.TestCase):
    def test_load_and_footprint(self):
        results = {k: summarize(read(k), k) for k in ("light", "heavy", "junctions")}
        self.assertEqual(
            [results[k]["180"]["rows"][0]["choice"] for k in results],
            ["pos", "sop", "within"],
        )
        self.assertTrue(
            all(x["180"]["rows"][1]["choice"] == "sop" for x in results.values())
        )
        a, b = results["junctions"]["720"]["rows"]
        self.assertGreater(a["methods"]["fine"][0], 7)
        self.assertLess(b["methods"]["fine"][0], -7)

    def test_information_limit(self):
        data = samples()
        result = verdict(data["pooled/180"])
        self.assertEqual(result["status"], "cost_uncertainty")
        self.assertEqual(result["witness_counts"], [1, 1])
        self.assertGreater(F(result["best_guarantee"]["exact_table"]), F(1, 10))
        self.assertEqual(verdict(data["carry/180"])["eligible"], ["SOP"])
        self.assertEqual(verdict(data["light/180"])["status"], "count")
        self.assertEqual(verdict(data["pooled/720"])["counter"]["needed_gain"], 3)

    def test_wrong_top(self):
        tables = logic_tables(inputs())
        deck = netlist(1000, 1090, "fine", "* device graphs checked separately")[0]
        verify_first(deck, tables)
        bad = deck.replace("xsop0j nsop0p k0", "xsop0j nsop0p k1")
        self.assertNotEqual(deck, bad)
        with self.assertRaises(ValueError):
            verify_first(bad, tables)
