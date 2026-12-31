"""Compare the panel optimizer with exact envelope and exhaustive checks."""

import itertools
import json
import random
import unittest
from copy import deepcopy
from fractions import Fraction as F

from . import choose, panel
from .adversary import boundary
from .sample import example


def envelope(center, target, rows):
    """Independent optimum along a line cutting a two-dimensional box."""
    a, b = target
    if a == 0:
        if b == 0:
            return F(0) if center == 0 else None
        return envelope(center, (b, a), [(v, u) for u, v in rows])
    left, right = F(-1), F(1)
    if b:
        lo, hi = sorted(((center - a) / b, (center + a) / b))
        left, right = max(left, lo), min(right, hi)
    elif abs(center) > abs(a):
        return None
    if left > right:
        return None
    # After x=(C-b*y)/a, the maximum of all signed readings is
    # piecewise linear. It attains a minimum at a boundary or a crossing.
    lines = [(F(0), F(0))]
    for u, v in rows:
        lines.extend((s * u * center / a, s * (v - u * b / a)) for s in (1, -1))
    checks = {left, right}
    for (p, m), (q, n) in itertools.combinations(lines, 2):
        if m != n:
            y = (q - p) / (m - n)
            if left <= y <= right:
                checks.add(y)
    return min(max(p + m * y for p, m in lines) for y in checks)


class Panels(unittest.TestCase):
    def test_exact_line_envelopes(self):
        rng = random.Random(928477)
        for _ in range(96):
            data = {
                "schema": "sv-wire-panel-v1",
                "center_ff": rng.randint(-6, 6),
                "target_ff": [rng.randint(-4, 4) for _ in range(2)],
                "rows_ff": {
                    str(i): [rng.randint(-4, 4) for _ in range(2)]
                    for i in range(rng.randint(1, 5))
                },
                "error_factors": {"0": "3/7"},
            }
            p = panel.load(json.dumps(data).encode())
            for k in range(len(p.rows) + 1):
                limits = [
                    envelope(p.center, p.target, rows)
                    for rows in itertools.combinations(p.rows, k)
                ]
                actual = panel.verify(p, k, choose.optimize(p, k))
                self.assertEqual(actual, None if limits[0] is None else max(limits))

    def test_all_mask_families(self):
        n = 3
        mask = (1 << n) - 1
        for membership in range(1 << (1 << n)):
            quiet = [i for i in range(mask + 1) if membership >> i & 1]
            for k in range(n + 1):
                misses = [
                    x
                    for x in range(mask + 1)
                    if x.bit_count() <= k and not any(q & x == x for q in quiet)
                ]
                result = choose.hitter([mask ^ q for q in quiet], range(n), k)
                self.assertEqual(panel.covered(n, k, quiet), not misses)
                self.assertEqual(result is None, not misses)
                if result is not None:
                    self.assertIn(sum(1 << i for i in result), misses)
                    self.assertEqual(len(result), k)

    def test_signed_dependent_and_unused_rows(self):
        for sign in (-1, 1):
            e, x, y = boundary(sign, [2], [[-2]])
            self.assertEqual((e, x, y), (1, (F(sign, 2),), (-1,)))
        p = panel.load(
            b'{"schema":"sv-wire-panel-v1","center_ff":"-2/3","target_ff":[1,-1],"rows_ff":{"a":[1,1],"b":[-1,-1],"off":[0,0],"ideal":[-2,2]}}'
        )
        self.assertEqual(panel.verify(p, 1, choose.optimize(p, 1)), F(4, 3))
        self.assertEqual(panel.verify(p, 3, choose.optimize(p, 3)), F(4, 3))
        self.assertEqual(panel.verify(p, 0, choose.optimize(p, 0)), 0)

    def test_irregular_higher_dimensions(self):
        rng = random.Random(337)
        for _ in range(120):
            n = rng.randint(1, 6)
            count = rng.randint(1, 6)
            p = panel.load(
                json.dumps(
                    {
                        "schema": "sv-wire-panel-v1",
                        "center_ff": rng.randint(-3, 3),
                        "target_ff": [rng.randint(-4, 4) for _ in range(n)],
                        "rows_ff": {
                            str(i): [rng.randint(-5, 5) for _ in range(n)]
                            for i in range(count)
                        },
                    }
                ).encode()
            )
            budget = rng.randint(0, count)
            radius = panel.verify(p, budget, choose.optimize(p, budget))
            if radius is not None:
                brute = max(
                    boundary(p.center, p.target, group)[0]
                    for group in itertools.combinations(p.rows, budget)
                )
                self.assertEqual(radius, brute)

    def test_real_six_wire_panel(self):
        p = panel.load(example())
        self.assertEqual((p.center, len(p.rows), len(p.target)), (F("0.00136"), 6, 14))
        for k, limit in ((4, 0), (5, F("0.000216")), (6, F(17, 75000))):
            record = choose.optimize(p, k)
            self.assertEqual(panel.verify(p, k, record), limit)

    def test_cannot_hide_a_missing_witness_or_change_claim(self):
        raw = example()
        p = panel.load(raw)
        doc = choose.optimize(p, 5)
        self.assertEqual(len(doc["zero_points"]), 6)
        with self.assertRaises(ValueError):
            panel.verify(panel.load(raw + b" "), 5, doc)
        for key, value in (
            ("limit_ff", "0.000217"),
            ("limit_ff", None),
            ("budget", True),
            ("selection", ["missing"]),
            ("multipliers", ["0"] * 5),
            ("zero_points", doc["zero_points"][:-1]),
            ("approved", True),
            ("decision", "GO"),
            ("measurements", False),
            ("extra", 1),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                panel.verify(p, 5, doc | {key: value})
        for bad in ("3", "NaN", True, 0.5):
            changed = deepcopy(doc)
            changed["zero_points"][0][0] = bad
            with self.assertRaises(ValueError):
                panel.verify(p, 5, changed)

    def test_schema_refuses_ambiguous_numbers_and_unused_fields(self):
        doc = json.loads(example())
        first = next(iter(doc["rows_ff"]))
        for key, value in (
            ("schema", None),
            ("target_ff", [1]),
            ("rows_ff", {}),
            ("center_ff", False),
            ("center_ff", 0.1),
            ("center_ff", "1/0"),
            ("center_ff", "NaN"),
            ("error_factors", {first: 0}),
            ("error_factors", {"other": "1/5"}),
            ("note", "x"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                panel.load(json.dumps(doc | {key: value}).encode())
        with self.assertRaises(ValueError):
            panel.load(b'{"center_ff":0,"center_ff":1,' + example()[1:])
        for k in (-1, 7, False):
            with self.assertRaises(ValueError):
                choose.optimize(panel.load(example()), k)
