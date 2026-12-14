"""Prove that the query path cannot read future, skipped or aliased results."""

import unittest
from itertools import product

import adaptive as a
import checker


class Scheduling(unittest.TestCase):
    def test_skip(self):
        lower = {"a": 50, "b": 60, "c": 70, "d": 80}
        called = []

        def execute(k):
            called.append(k)
            self.assertIn(k, ("a", "b"))
            return 40 if k == "a" else 51

        result = a.dispatch(
            lower, {"baseline": list(lower), "learned": ["b", "a", "d", "c"]}, execute
        )
        self.assertEqual(called, ["a", "b"])
        self.assertEqual(result["baseline"]["completed"], ["a"])
        self.assertEqual(result["learned"]["completed"], ["b", "a"])
        self.assertEqual(result["learned"]["choice"], "a")
        for f in result["observed_fs"]:
            self.assertIn(f, called)

    def test_missing(self):
        with self.assertRaises(ValueError):
            a.dispatch(
                {"u": 3, "v": 1},
                {"baseline": ["v", "u"], "learned": ["u", "v"]},
                lambda _: None,
            )

    def test_hidden(self):
        # Change every unobserved cost. Neither the lookup order nor the answer can change.
        order = {"learned": ["b", "a", "c"], "baseline": ["a", "b", "c"]}
        left = {"a": 4, "b": 5, "c": 6}
        for x, y, z in product((1, 6, 7), repeat=3):
            full = {"a": x, "b": y, "c": z}
            r = a.dispatch(left, order, full.get)
            hidden = {k: v if k in r["executed"] else 10**8 for k, v in full.items()}
            self.assertEqual(r, a.dispatch(left, order, hidden.get))

    def test_actual_locks(self):
        self.assertEqual(a.analysis_lock.check(), a.SEAL)
        lock = checker.doc("before-right")
        for task in a.p.TASKS:
            first, order = a.plan(lock, task)
            self.assertEqual(first.keys(), set(a.METHODS))
            # Artificially make each right cost equal to the corresponding floor.
            trial = a.dispatch(first, order, first.get)
            self.assertEqual(len(trial["baseline"]["completed"]), 1)
            self.assertEqual(
                trial["learned"]["certificate"]["upper_fs"], min(first.values())
            )


if __name__ == "__main__":
    unittest.main()
