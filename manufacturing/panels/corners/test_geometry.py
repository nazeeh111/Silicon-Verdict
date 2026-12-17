import itertools
import unittest

from . import audit, dual, model


class Geometry(unittest.TestCase):
    def test_record_and_deletion(self):
        doc = audit.ledger()
        a, b = audit.boxes("four-3"), audit.boxes("exchange4-3")
        audit.budget(a, b, doc["aggregate"])
        for key in (
            "extra_empty_nm2",
            "stack_gap_nm",
            "side_gap_nm",
            "aggregate_surplus_nm2",
        ):
            row = dict(doc["aggregate"])
            row[key] += 1
            with self.subTest(field=key), self.assertRaises(ValueError):
                audit.budget(a, b, row)
        self.assertEqual(doc["pools"]["last_pass_nm"], 320)
        self.assertEqual(doc["last_rim_nm"], 325)
        self.assertEqual(
            [p["area_nm2"] >= model.GOAL for p in doc["perimeter"]], [True, True, False]
        )
        for mode, (key, edge, name) in audit.LAYOUTS.items():
            count = audit.validate(audit.boxes(name), [], edge) + model.SOURCES[key]
            self.assertEqual(count, doc["diagnostics"][mode]["M2_nm2"])

    def test_exact_gaps(self):
        r = (420, 420, 1420, 1420)
        self.assertEqual(audit.validate([r], [(1672, 1756, 2200, 2300)], 420), 1000000)
        self.assertRaises(
            ValueError, audit.validate, [r], [(1672, 1755, 2200, 2300)], 420
        )
        self.assertRaises(ValueError, audit.validate, [r, r], [], 420)
        self.assertRaises(ValueError, audit.validate, [(415, 420, 1420, 1420)], [], 420)
        self.assertRaises(ValueError, audit.validate, [(421, 420, 1421, 1420)], [], 420)
        self.assertRaises(
            ValueError, audit.validate, [r, (1835, 420, 2835, 1420)], [], 420
        )
        self.assertEqual(audit.validate([r, (1840, 420, 2840, 1420)], [], 420), 2000000)
        self.assertEqual(audit.union([(0, 0, 3, 3), (0, 0, 3, 3), (2, 2, 5, 5)]), 17)

    def test_cap_and_membership(self):
        r = (420, 420, 5410, 5420)
        self.assertEqual(model.expand(r, 210), (410, 420, 5410, 5420))
        self.assertEqual(model.expand(r, 420), r)
        with self.assertRaises(ValueError):
            model.read_boxes("5 10 20 30\n1 2 3 4\n")

    def test_conflict_payments(self):
        a = [(0, 0, 1000, 1100), (1450, 0, 3450, 1480), (4000, 0, 5100, 1100)]
        b = [(200, 0, 2250, 1250), (2710, 0, 4070, 1100)]
        pool = a + b
        legal = [
            list(group)
            for k in range(6)
            for group in itertools.combinations(pool, k)
            if all(dual.apart(p, q) for p, q in itertools.combinations(group, 2))
        ]
        chosen = sorted(max(legal, key=lambda g: sum(map(dual.area, g))))
        charges = dual.weights(a, b)
        self.assertEqual(
            dual.verify(a, b, chosen, charges), sum(map(dual.area, chosen))
        )
        self.assertRaises(ValueError, dual.verify, a, b, chosen, charges[:-1])
        self.assertRaises(ValueError, dual.verify, a, b, chosen, charges + [[0, 0, 1]])
        self.assertRaises(ValueError, dual.verify, a, b, chosen, [[0, 1, 1]])
        self.assertRaises(ValueError, dual.verify, a, b, sorted(pool), charges)


if __name__ == "__main__":
    unittest.main()
