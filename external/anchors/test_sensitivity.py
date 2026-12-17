"""Recalculate the small common-gain and attrition results without a sorting proof."""

import copy
import csv
import json
import unittest
from fractions import Fraction as Q
from itertools import combinations

from . import sensitivity as post
from . import timeline

DATA = post.FOLDER


def table(name):
    with (DATA / name).open(encoding="ascii", newline="") as stream:
        return list(csv.reader(stream))[1:]


def parse(name):
    return json.loads((DATA / name).read_bytes())


def switches():
    # Proportional score for the inverse cost. Larger is better.
    rank = {
        (device, v, b, c): Q(f) ** 2 / abs(Q(i))
        for device, v, b, c, f, i, _ in table("assessment.csv")
    }
    result = {}
    for v, b, c, i, j, left, right, *_ in table("choices.csv"):
        if left == right:
            continue
        if (i, j, left, right) != ("7", "9", "L", "R"):
            raise ValueError("two-device hypothesis does not apply")
        result[int(v), int(b), int(c)] = rank[j, v, b, c] / rank[i, v, b, c]
    return result


def term(z):
    return max(z, 1) - max(1 / z, 1)


class Stress(unittest.TestCase):
    def test_deletions(self):
        # Enumerate all masks over the changed settings in one integer scale.
        import math

        delta = {k: term(v) for k, v in switches().items()}
        self.assertEqual(len(delta), 14)
        scale = math.lcm(*(v.denominator for v in delta.values()))
        weights = {k: int(v * scale) for k, v in delta.items()}
        optimum = []
        for n in range(15):
            minimum = sum(weights.values()) - max(
                sum(weights[k] for k in omitted) for omitted in combinations(delta, n)
            )
            optimum.append(minimum)
        first = next(i for i, v in enumerate(optimum) if v <= 0)
        rec = parse("sensitivity.json")["decision_minus_fit_setting_deletion"]
        self.assertEqual(first, rec["count"])
        self.assertEqual(first, 10)
        keep = set(delta) - {tuple(t) for t in rec["one_witness"]}
        self.assertEqual(len(keep), 14 - first)
        self.assertEqual(sum(weights[k] for k in keep), optimum[first])
        self.assertGreater(optimum[first - 1], 0)

    def test_global_multipliers(self):
        # One pair of opposing die-level gains attains each endpoint on every
        # differing prediction. Reuse it across the entire target grid.
        z = switches()

        def adverse(h):
            left = (1 - h) / (1 + h) ** 2
            right = (1 + h) / (1 - h) ** 2
            return sum(term(v * left / right) for v in z.values()) / 2040

        doc = parse("sensitivity.json")
        start, stop = doc["critical_target_gain_units_1e12"]
        self.assertEqual(stop - start, 1)
        self.assertGreater(adverse(Q(start, 10**12)), 0)
        self.assertLessEqual(adverse(Q(stop, 10**12)), 0)
        for offset, label in (
            (1, "adverse_gain_half_percent"),
            (-1, "favorable_gain_half_percent"),
        ):
            v = adverse(Q(offset, 200)) * 10**9
            lo, hi = doc[label]
            self.assertTrue(lo <= v <= hi)
            self.assertGreater(lo, 0)

    def test_cannot_substitute_runs(self):
        for stage in ("collect", "assess"):
            reference = parse(stage + "-receipt.json")
            meta = parse(stage + "-run.json")
            timeline.snapshot(stage, meta, reference)
            for k, v in (
                ("source", "0" * 40),
                ("job", -1),
                ("issue_sha256", "1" * 64),
                ("project_hardware", True),
            ):
                with self.subTest(field=k), self.assertRaises(ValueError):
                    timeline.snapshot(stage, meta, {**reference, k: v})
            bad = copy.deepcopy(reference)
            bad["download"]["created_at"] = "2020-01-01T00:00:00Z"
            with self.assertRaises(ValueError):
                timeline.snapshot(stage, meta, bad)
            with self.assertRaises(ValueError):
                timeline.snapshot(stage, {**meta, "run_attempt": 2}, reference)

    def test_display(self):
        self.assertEqual(
            json.loads(json.dumps(post.operate())), parse("sensitivity.json")
        )


if __name__ == "__main__":
    unittest.main()
