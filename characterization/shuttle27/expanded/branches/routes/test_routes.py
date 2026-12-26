"""Exercise physical losses, both witnesses and independent policy selection."""

import copy
import json
import unittest

from . import independent as other
from . import policies as p


class Menu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(p.OUTPUT.read_bytes())
        cls.free = p.place.free_grid()
        cls.routes = tuple(map(tuple, cls.record["optimum"]["routes"]))
        cls.demo = cls.record["examples"]

    def test_exact_census(self):
        self.assertEqual(p.verify(), self.record)
        self.assertEqual(other.audit(self.record), (120, 288100, 9, 9))
        self.assertEqual(self.record["census"][2]["by_guarantee"]["14"], 12096)

    def test_losses(self):
        self.assertEqual(self.demo["no_loss"]["three_routes"]["panels"], 158400)
        self.assertEqual(self.demo["inside_square"]["lost"], [545])
        self.assertNotIn(545, p.ADDRESSES)
        self.assertFalse(self.demo["inside_square"]["fixed_preferred_survives"])
        self.assertNotIn(
            545, self.demo["inside_square"]["three_routes"]["choice"]["sites"]
        )
        self.assertEqual(self.demo["all_blocked"]["unrestricted"]["panels"], 0)
        self.assertIsNone(self.demo["all_blocked"]["three_routes"]["choice"])

    def test_mandatory_assignments(self):
        sole = set()
        for row in self.demo.values():
            if len(row["lost"]) != 14:
                continue
            survivors = [
                key
                for key in self.routes
                if p.panels(self.free, row["lost"], [key])["panels"]
            ]
            self.assertEqual(len(survivors), 1)
            sole.add(survivors[0])
            alone = p.panels(self.free, row["lost"], survivors)
            self.assertEqual(alone, row["three_routes"])
        self.assertEqual(sole, set(self.routes))

    def test_each_lost_role(self):
        free, small, large, _ = other.geometry()
        self.assertTrue(set(p.ADDRESSES) <= free)
        for x in p.ADDRESSES:
            self.assertEqual(
                p.panels(self.free, [x], self.routes),
                other.remaining(small, large, {x}, self.routes),
            )

    def test_prepared_ties(self):
        # The original ready list prioritizes order. This comparison
        # minimizes bit edits first and uses addresses on an exact tie.
        for losses, expected in [
            (
                [416, 418, 420, 422, 424, 428, 430],
                [426, 490, 562, 626, 819, 883, 690, 754],
            ),
            ([416, 420, 422], [418, 482, 560, 624, 817, 881, 682, 746]),
        ]:
            with self.subTest(losses=losses):
                self.assertEqual(p.ready(losses)["chosen"], expected)
                original = p.menu.select(p.menu.checked(), losses, include=True)
                self.assertNotEqual(original["chosen"], expected)
                self.assertEqual(original["remaining"], p.ready(losses)["remaining"])

    def test_wrong_loss(self):
        for group in ([0], [420, 420], [None], [421.0], [True], [-1], ["545"]):
            with self.subTest(losses=group), self.assertRaises(ValueError):
                p.panels(self.free, group, self.routes)
        for menu in ([], self.routes + self.routes, [(9, 9, 9, 9)]):
            with self.assertRaises(ValueError):
                p.panels(self.free, [], menu)

    def test_corrupt_cut_or_pack(self):
        _, small, large, strips = other.geometry()
        for key in ["strip_cuts", "strip_packings"]:
            witness = copy.deepcopy(self.record["proof"])
            witness[key][0][1] = witness[key][0][0]
            with self.assertRaises(ValueError):
                other.dual(witness, small, large, strips)

    def test_cannot_inflate_guarantee(self):
        forged = copy.deepcopy(self.record)
        forged["census"][0]["by_guarantee"] = {"14": 120}
        with self.assertRaisesRegex(ValueError, "menu counts"):
            other.audit(forged)
