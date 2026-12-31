"""Test the independent checker, report identity and actual DEF records."""

import csv
import io
import math
import random
import unittest
from copy import deepcopy
from fractions import Fraction as Q
from itertools import combinations

from . import audit as a
from . import bounds as b
from . import monitors as m
from . import routes as paths


class Certificates(unittest.TestCase):
    def test_disjoint_checker_on_arbitrary_signed_rows(self):
        rng = random.Random(113805)
        for _ in range(65):
            rows = {
                k: {j: v for j in range(8) if (v := rng.randrange(-2, 3))}
                for k in "abcde"
            }
            target = {j: rng.randrange(-8, 9) for j in range(8)}
            lookup = a.limits(rows, target)
            global_price = lookup(rows)
            for count in range(1, 6):
                barrier = Q(rng.randrange(41), 2)
                families = a.families(global_price, count, barrier)
                valid = set()
                for gs in combinations(rows, count):
                    self.assertEqual(
                        lookup(gs), m.gains({k: rows[k] for k in gs}, target)
                    )
                    if sum(global_price[k] for k in gs) > barrier:
                        valid.add(gs)
                self.assertEqual({tuple(sorted(s)) for s in families}, valid)
                self.assertEqual(len(families), len(valid))

    def test_unique_eight_wire_set(self):
        model = "carrytile-b112"
        key = model + "/initial-bare"
        data, _ = a.read(b.HERE / (model + ".json.z"))
        block = data["changes"]["initial-bare"]
        claim = a.read(b.HERE / "observers.json")[0]["results"][key]
        certificates = a.read(b.HERE / "witnesses.json.z")[0][key]
        self.assertEqual(len(block["clocks"]), 44)
        self.assertEqual(math.comb(44, 8), 177232627)
        self.assertEqual(len(certificates), 71)
        self.assertEqual(claim["search"][-1]["counterexamples"], 70)
        selected = tuple(claim["example"])
        self.assertIn("clk", selected)
        center, _, rows, target = a.decode(block)
        witness = certificates[",".join(selected)]
        self.assertGreater(a.check_answer(selected, witness, rows, target, center), 0)
        self.assertEqual(paths.coverage(claim, certificates)[0], 7)
        with self.assertRaisesRegex(ValueError, "margin"):
            a.check_answer(selected, ["yes", [0] * len(selected)], rows, target, center)
        loser = next(k for k, v in certificates.items() if v[0] == "no")
        self.assertIsNone(
            a.check_answer(loser.split(","), certificates[loser], rows, target, center)
        )
        corrupted = deepcopy(certificates[loser])
        corrupted[1] = [0] * len(corrupted[1])
        with self.assertRaisesRegex(ValueError, "counterexample"):
            a.check_answer(loser.split(","), corrupted, rows, target, center)

    def test_clock_routes(self):
        data = list(csv.DictReader(io.StringIO(paths.build().decode())))
        self.assertEqual(len(data), 324)
        keys = {r["contrast"] for r in data}
        self.assertEqual(len(keys), 6)
        for key in keys:
            group = [r for r in data if r["contrast"] == key]
            self.assertEqual(len(group), len({r["wire"] for r in group}))
            self.assertEqual(sum(int(r["sinks"]) for r in group), 142)
            self.assertEqual(sum(int(r["children"]) for r in group), len(group) - 1)
            chosen = [r for r in group if r["example"] == "1"]
            if key == "carrytile-b112/initial-bare":
                self.assertEqual(sum(int(r["sinks"]) for r in chosen), 22)
                self.assertEqual(len(chosen), 8)
                self.assertTrue(all(r["mandatory"] == "1" for r in chosen))

    def test_def_geometry_rejects_diagonal_and_partial_routes(self):
        result = paths.wire(
            [
                "+ ROUTED Metal3 ( 20 30 ) ( * 42 )",
                "NEW Metal2 ( 20 42 ) ( 14 * 0 )",
                "NEW Metal2 ( 20 42 ) Via2_YX",
            ]
        )
        self.assertEqual((result["length_nm"], result["vias"]), (18, 1))
        for line in [
            "NEW Metal3 ( 20 30 ) ( 20 42 )",
            "+ ROUTED Metal3 ( 20 30 ) ( 80 42 )",
            "+ ROUTED Metal3 ( 20 30 ) ( 20 42 ) junk",
            "+ ROUTED Metal3 ( 20 30 ) ( 20 154981 )",
        ]:
            with self.assertRaises(ValueError):
                paths.wire([line])

    def test_evidence_level(self):
        row = {"evidence": "isolated_capacitor_model", **b.HOLD}
        a.model(row)
        for k, v in [
            ("approved", 1),
            ("integrated", True),
            ("physical", True),
            ("measurements", False),
        ]:
            with self.assertRaises(ValueError):
                a.model(row | {k: v})


if __name__ == "__main__":
    unittest.main()
