"""Exhaust all permutations using setup slacks, independently of the dynamic program."""

import csv
import unittest
from itertools import permutations, product

from . import offsets
from .test_agreement import panel_data


def exhaustive(values):
    # For a proposed total order, derive each offset lower bound against
    # every earlier job. This calculation uses no adjacent-gap reduction.
    jobs = sorted(values)
    links = {
        (i, j): max(b - a for a, b in zip(values[j], values[i], strict=True))
        for i in jobs
        for j in jobs
    }
    best = None
    for order in permutations(jobs):
        potentials = {}
        for j in order:
            b = 0
            for i, u in potentials.items():
                b = max(b, u + links[i, j])
            if best is not None and b >= best:
                break
            potentials[j] = b
        else:
            best = max(potentials.values())
            if best == 0:
                break
    return best


def direct(values):
    # Microscopic control with integer shifts translated to a zero minimum.
    jobs = sorted(values)
    for cap in range(15):
        for q in product(range(cap + 1), repeat=len(jobs)):
            shifted = sorted(
                [tuple(t + v for t in values[k]) for k, v in zip(jobs, q, strict=True)]
            )
            if all(list(col) == sorted(col) for col in zip(*shifted, strict=True)):
                return cap
    raise AssertionError("unbounded micro problem")


class Shared(unittest.TestCase):
    def test_exact(self):
        for v in (
            {"a": [3, 7], "b": [5, 4], "c": [8, 2]},
            {"a": [1, 1], "b": [1, 1]},
            {"a": [1, 7, 2], "b": [4, 3, 5], "c": [6, 3, 2]},
            {"a": [10, 11, 12], "b": [12, 10, 11], "c": [11, 12, 10]},
            {"a": [3, 6, 9]},
        ):
            answer = offsets.fit(v)["shared_2r_fs"]
            self.assertEqual(answer, exhaustive(v))
            self.assertEqual(answer, direct(v))

    def test_detect_mutations(self):
        v = {"a": [1, 4], "b": [3, 2]}
        for w, order, offset in [
            (1, ["a", "b"], {"a": -1, "b": 1}),
            (1, ["a", "b"], {"a": -2, "b": 2}),
            (2, ["a", "a"], {"a": 0, "b": 0}),
        ]:
            with self.assertRaises(ValueError):
                offsets.verify_witness(v, w, order, offset)
        with self.assertRaises(ValueError):
            offsets.fit({"a": [0]})

    def test_all_settings(self):
        pred, values = panel_data()
        with offsets.TABLE.open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 320)
        seen = set()
        for r in rows:
            identity = r["run"], r["task"], r["panel"]
            self.assertNotIn(identity, seen)
            seen.add(identity)
            jobs = pred["cohorts"][identity[0]][identity[1]]["available"].values()
            times = {k: values[k][identity[2]] for k in jobs}
            unresolved = sum(t is None for row in times.values() for t in row)
            self.assertEqual(int(r["missing"]), unresolved)
            if unresolved:
                self.assertFalse(r["shared_2r_fs"] or r["order"] or r["offsets_2fs"])
                continue
            limit = int(r["shared_2r_fs"])
            order = r["order"].split()
            delta = list(map(int, r["offsets_2fs"].split()))
            self.assertCountEqual(order, times.keys())
            self.assertEqual(max(map(abs, delta)), limit)
            adjusted = [
                [2 * t + u for t in times[j]] for j, u in zip(order, delta, strict=True)
            ]
            for col in zip(*adjusted, strict=True):
                self.assertEqual(sorted(col), list(col))
            self.assertEqual(exhaustive(times), limit, identity)


if __name__ == "__main__":
    unittest.main()
