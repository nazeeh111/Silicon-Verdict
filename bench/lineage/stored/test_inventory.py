"""Independent scoring against deterministic random readout intervals."""

import random
import unittest

from . import inventory, model


class Independent(unittest.TestCase):
    def test_grid(self):
        rng = random.Random(9913)

        def values(low, high):
            return {c: rng.randint(low, high) for c in model.base.CORNERS}

        for width in (1, 2):
            for _ in range(100):
                floor = values(800_000, 1_200_000)
                hold = values(1, 200_000)
                for order in model.base.ORDERS:
                    views = []
                    for j in range(width):
                        rows = {}
                        for c in model.base.CORNERS:
                            entries = []
                            for k in range(4):
                                delta = (
                                    500_000
                                    if ((k < 2) == (order == "alternative"))
                                    else 0
                                )
                                a = delta + rng.randint(680_000, 1_320_000)
                                entries.append([a, a + rng.randint(0, 110_000)])
                            rows[c] = entries + [[rng.randint(600_000, 1_100_000)] * 2]
                        views.append(rows)
                    self.assertEqual(
                        model.record(views, floor, hold, order),
                        inventory.compare(views, floor, hold, order),
                    )
