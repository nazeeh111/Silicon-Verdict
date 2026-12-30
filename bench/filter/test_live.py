"""Regression tests for the mapping proof, stopping rule and saved selective run."""

import unittest
from copy import deepcopy
from fractions import Fraction as Q

import formal
import freeze
import schedule
import selected
import smooth
import verify


class Selective(unittest.TestCase):
    def test_constant_output(self):
        records = freeze.read(smooth.GRAPHS)
        n = 0
        for tag, row in records.items():
            a, b = map(int, tag.split("-")[:2])
            g = row["graph"]
            if "0" not in g["nets"]["captured"]:
                continue
            n += 1
            formal.verify(g, a, b, symmetric=True)
            bit = g["nets"]["captured"].index("0")
            self.assertEqual(g["nets"]["y"][bit], "0")
            for field in ["captured", "y", "both"]:
                fake = deepcopy(g)
                for k in ["captured", "y"] if field == "both" else [field]:
                    fake["nets"][k][bit] = "1"
                with self.assertRaises(ValueError):
                    formal.verify(fake, a, b, symmetric=True)
        self.assertEqual(n, 4)

    def test_wrong_logic_fails(self):
        graphs = freeze.read(smooth.GRAPHS)
        key = next(iter(graphs))
        rec = graphs[key]
        a, b = map(int, key.split("-")[:2])
        g = deepcopy(rec["graph"])
        g["nets"]["samples"].reverse()
        with self.assertRaises(ValueError):
            formal.verify(g, a, b, symmetric=True)
        with self.assertRaises(ValueError):
            formal.verify(rec["graph"], a, b)

    def test_missing_queried_value(self):
        decision, r, maps = selected.load()
        missing = deepcopy(r)
        missing.pop(next(iter(missing)))
        with self.assertRaises((KeyError, ValueError)):
            selected.verify_selective(decision, missing, maps)
        label = selected.tasks()[0]
        for key, value in [
            ("design", "unsupported"),
            ("period", "3"),
            ("unrouted", []),
        ]:
            bad = deepcopy(decision)
            bad["tasks"][label][key] = value
            with self.assertRaises(ValueError):
                selected.verify_selective(bad, r, maps)

    def test_changed_cost(self):
        data = verify.read("selective.json.z")
        doc = data[next(iter(data))]
        self.assertGreater(verify.inspect(doc), Q(0))
        for k in ("period", "text", "sha256", "start", "end"):
            fake = dict(doc)
            fake[k] += "0"
            with self.assertRaises(ValueError):
                verify.inspect(fake)

    def test_tolerance(self):
        csv = schedule.HEADER + "\nFast,J,1,10201\nSlow,J,1,10000\nSlow,K,99,\n"
        state = schedule.parse(csv)
        small = schedule.frontier(state, 20099)
        self.assertEqual(small["worst_case_effort"], 99)
        self.assertEqual(small["minimum_stop_ppm"], 20100)
        self.assertEqual(schedule.frontier(state, 20100)["choice"], "Fast")


if __name__ == "__main__":
    unittest.main()
