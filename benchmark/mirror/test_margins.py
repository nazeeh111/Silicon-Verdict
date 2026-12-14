"""Finite completions and a worst tie for the stability extension."""

import unittest
from itertools import permutations, product

import margins as m


class Stability(unittest.TestCase):
    def test_all_three_label_panels(self):
        labels = "abc"
        n = 0
        for sample in product((1, 2, 3), repeat=6):
            l = dict(zip(labels, sample[:3], strict=True))
            r = dict(zip(labels, sample[3:], strict=True))
            for e in (0, 1):
                objective = m.exact(l, r, e)
                self.assertEqual(objective, m.enumerate_min(l, r, e)[:3])
                for order in permutations(labels):
                    issued = []

                    def read(x, issued=issued, r=r):
                        self.assertNotIn(x, issued)
                        issued.append(x)
                        return r[x]

                    choice = m.ask(l, read, order, e)
                    self.assertEqual(issued, choice["queries"])
                    self.assertEqual(choice["robust"], objective[2])
                    self.assertGreaterEqual(len(issued), objective[1])
                n += 1
        self.assertEqual(n, 1458)

    def test_close_unseen(self):
        left = {"a": 2, "b": 4, "c": 5}
        self.assertIsNone(m.ready(left, {"a": 1}, 1))
        self.assertFalse(m.ready(left, {"a": 1, "b": 4}, 1))
        self.assertTrue(m.ready(left, {"a": 1, "b": 5}, 1))

    def test_must_certify_value(self):
        self.assertIsNone(m.ready({"a": 1, "b": 2, "c": 4}, {"b": 5, "c": 5}, 1))

    def test_two_query_witness(self):
        left = {"a": 4, "b": 4, "c": 4, "d": 4}
        right = {"a": 7, "b": 9, "c": 4, "d": 6}
        self.assertEqual(m.exact(left, right, 1), (1, 2, False))
        issued = m.ask(left, right.__getitem__, list(left), 1)
        self.assertEqual(issued["queries"], list(left))

    def test_invalid_radius(self):
        for e in (-1, True, 1.5):
            with self.assertRaises(ValueError):
                m.ready({"a": 5}, {"a": 5}, e)


if __name__ == "__main__":
    unittest.main()
