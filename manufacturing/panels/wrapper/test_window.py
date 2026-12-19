"""Small deterministic controls for the two area audits."""

import random
import unittest

from . import local, reader, recount, sweep


class Window(unittest.TestCase):
    def test_exact_complete_windows(self):
        rng = random.Random(27)
        for w, h, n in ((7, 8, 4), (12, 14, 3), (5, 5, 4), (4, 6, 2)):
            for matrix in (
                [[0] * w for _ in range(h)],
                [[rng.randrange(21) for _ in range(w)] for _ in range(h)],
            ):
                got = sweep.translate(matrix, n)
                for field, offset, span, which in (
                    ("grid_min", 0, n, min),
                    ("grid_max", 0, n, max),
                    ("interior", 1, n - 1, min),
                    ("exterior", 0, n + 1, max),
                ):
                    limit = 1 if field in ("interior", "exterior") else 0
                    items = [
                        [
                            sum(
                                sum(row[x + offset : x + offset + span])
                                for row in matrix[y + offset : y + offset + span]
                            ),
                            x,
                            y,
                        ]
                        for y in range(h - n + 1 - limit)
                        for x in range(w - n + 1 - limit)
                    ]
                    best = which(items, key=lambda m: m[0])
                    self.assertEqual(got[field], best)
                    other = reader.scan(matrix, span, offset)
                    self.assertEqual(other[0 if which == min else 1], best)
                    self.assertEqual(other[-1], len(items))

    def test_threshold_is_strict(self):
        budget = 2 * recount.TILE
        low = recount.LOCAL // 4
        upper = 3 * low
        for delta in (-1, 0, 1):
            amount = low + budget + delta
            row = sweep.price(amount, amount, amount, amount, recount.LOCAL, 25, 75)
            self.assertEqual(row["two"], "certified" if delta > 0 else "counterexample")
        data = sweep.price(
            low + budget - 1,
            upper - budget,
            low + budget + 1,
            upper - budget - 1,
            recount.LOCAL,
            25,
            75,
        )
        self.assertEqual(data["two"], "unresolved")
        data = sweep.price(
            low + budget + 1,
            upper - budget - 1,
            low + budget + 1,
            upper - budget - 1,
            recount.LOCAL,
            25,
            75,
            1,
        )
        self.assertEqual(data["two"], "unresolved")
        self.assertEqual(
            local.witness({"upper_nm2": low + budget})["sufficient_tiles"], 3
        )
        self.assertEqual(
            local.witness({"upper_nm2": low + budget - 1})["sufficient_tiles"], 2
        )

    def test_controls(self):
        with self.assertRaisesRegex(ValueError, "window order"):
            sweep.price(5, 7, 9, 11, 100, 25, 75)
        with self.assertRaisesRegex(ValueError, "material range"):
            recount.material([4, 8, 0, 4, 12], 10)
        with self.assertRaisesRegex(ValueError, "slit or overlap"):
            recount.material([3, 6, 0, 3, 8], 10)
        with self.assertRaisesRegex(ValueError, "site inventory"):
            local.assess({}, {})

    def test_faults_in_real_placement(self):
        data = local.read("27a")["slots"]
        cases = local.spots.locations(recount.catalog("27a"))
        first = next(iter(data.values()))
        pick = first["candidates"]["four/original"]
        pick["added_nm2"] += 1
        with self.assertRaisesRegex(ValueError, "single-layer area"):
            local.assess(data, cases)
        pick["added_nm2"] -= 1
        first["before_nm2"] += 1
        with self.assertRaisesRegex(ValueError, "local frame"):
            local.assess(data, cases)
