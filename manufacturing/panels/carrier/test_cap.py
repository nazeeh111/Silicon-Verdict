"""Check the envelope against direct enumeration on small continuous-origin cells."""

import itertools
import random
import unittest

from . import cap


def naive(width, height, s, step, wires):
    # Test both far sides of the closed origin box against the conductor.
    reached = set()
    for x, y in itertools.product(range(-s, width, step), range(-s, height, step)):
        excluded = False
        for a, b, u, v in wires:
            dx = max(0, a - x - s, x + step - u)
            dy = max(0, b - y - s, y + step - v)
            excluded |= any(dx <= p and dy <= q for p, q in cap.covers())
        if not excluded:
            reached.add((x, y))
    return reached


def slow_support(width, height, s, h, admitted):
    rows = []
    for t in range(-210, height + 210, h):
        mask = 0
        for i, x in enumerate(range(-210, width + 210, h)):
            if any(
                a - 210 <= x < a + s + h + 210 and b - 210 <= t < b + s + h + 210
                for a, b in admitted
            ):
                mask |= 1 << i
        rows.append(mask)
    return rows


class Geometry(unittest.TestCase):
    def test_growth(self):
        for n in (1, 2, 3, 12, 31, 40, 126):
            for b in (0, 5, 39, 72):
                self.assertEqual(
                    cap.grow(b, n),
                    sum(
                        1 << k
                        for k in {
                            i + shift
                            for i in range(8)
                            if b & (1 << i)
                            for shift in range(n)
                        }
                    ),
                )
        rows = [1, 2, 7, 15, 101, 9, 2, 0, 2]
        for n in (1, 2, 4, 8, 9):
            expected = []
            for p in range(len(rows) - n + 1):
                word = 0
                for current in rows[p : p + n]:
                    word |= current
                expected.append(word)
            self.assertEqual(list(cap.windows(iter(rows), n)), expected)

    def test_complete_origin_boxes(self):
        rng = random.Random(27)
        for h in (20, 10):
            w, hgt, s = 680, 620, 100
            examples = [
                [],
                [(420, 420, 440, 515)],
                [(418, 419, 443, 608), (3, 3, 31, 8)],
            ]
            examples.extend(
                [(rng.randrange(0, 650), rng.randrange(0, 585), 675, 601)]
                for _ in range(3)
            )
            for wires in examples:
                allowed = naive(w, hgt, s, h, wires)
                actual = {
                    (x * h - s, y * h - s)
                    for y, mask in enumerate(cap.origins(s, h, wires, w, hgt))
                    for x in range((w + s) // h)
                    if mask & (1 << x)
                }
                self.assertEqual(allowed, actual)
                self.assertEqual(
                    slow_support(w, hgt, s, h, allowed),
                    list(cap.support(s, h, wires, w, hgt)),
                )

    def test_no_exclusion_at_equality(self):
        self.assertTrue(all(p * p + q * q < 420**2 for p, q in cap.covers()))
        # The 1 um square at (0,0) just clears this conductor horizontally.
        for h in (10, 20):
            possible = list(cap.origins(1000, h, [(1420, 0, 1430, 400)], 1600, 400))
            self.assertTrue(possible[1000 // h] & (1 << (1000 // h)))

    def test_occupancy(self):
        for side in cap.SIDES:
            for a, b in itertools.product((1, 110, 500, side), repeat=2):
                enlarged = a * b + 420 * (a + b) + 88200
                self.assertLessEqual(a * b, cap.weight(side) * enlarged)
        self.assertLess(cap.weight(1000), cap.weight(3500))
        with self.assertRaisesRegex(ValueError, "area inventory"):
            cap.budget(10, 1, 2)
        with self.assertRaisesRegex(ValueError, "indivisible"):
            list(cap.support(1000, 13, []))
