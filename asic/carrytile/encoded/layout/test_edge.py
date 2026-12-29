"""Controls for the conditional perimeter search using real and miniature shapes."""

import unittest
from itertools import product

from manufacturing.density import combine
from manufacturing.panels.tile_edge import clearance

from . import edge


class Sweep(unittest.TestCase):
    def test_smaller_setback_does_not_change_pair_separation(self):
        a = (105, 105, 1105, 1105)
        edge.check_grid([a], [(1525, 105, 1700, 1105)], 105)
        with self.assertRaises(ValueError):
            edge.check_grid([a], [(1520, 105, 1700, 1105)], 105)
        with self.assertRaises(ValueError):
            edge.check_grid([a], [], 110)
        with self.assertRaises(ValueError):
            edge.check_grid([a, (1520, 105, 2520, 1105)], [], 105)

    def test_first_passing_margin_is_retained(self):
        start = [(420, 420, 1420, 1420)]
        drawn = edge.TARGET - 1_150_000

        def scans(m):
            if m == 420:
                return {
                    "rectangles": start,
                    "passes": [
                        [i, j, 0, 1, 1_000_000, drawn + 1_000_000]
                        for i, j in product(range(4), range(2))
                    ],
                }
            total = (1420 - m) * 1000
            return {
                "rectangles": [(m, 420, 1420, 1420)],
                "passes": [
                    [i, j, int(i + j == 0), 1, total, drawn + total]
                    for i, j in product(range(4), range(2))
                ],
            }

        replies = {str(m): scans(m) for m in edge.SEEDS}
        rows, (answer, boxes) = edge.search(replies, [], start, drawn)
        self.assertEqual(len(rows), 64)
        self.assertEqual(rows[0]["total_nm2"], drawn + 1_000_000)
        self.assertEqual(answer["edge_nm"], 270)
        self.assertEqual(answer["total_nm2"], edge.TARGET)
        self.assertEqual(combine.measure(boxes), 1_150_000)
        self.assertGreater(rows[-1]["total_nm2"], edge.TARGET)
        replies["210"]["passes"][0][4] -= 1
        with self.assertRaisesRegex(ValueError, "sweep progress"):
            edge.search(replies, [], start, drawn)

    def test_real_failures_and_neighbor(self):
        for m in edge.MODES:
            selection, raw, wires, shapes, drawn = edge.inputs(m)
            self.assertEqual(len(wires), selection["original"]["rectangles"])
            self.assertLess(drawn + combine.measure(shapes), edge.TARGET)
            self.assertEqual(
                edge.digest(edge.rebuild(selection, raw, shapes, 420)["filler"]),
                selection["streams"]["filler"],
            )
        a = {"fill": [(105, 105, 1105, 1105)], "wire": []}
        row = clearance.assess(a, a, (-1, 0), (True, False))
        self.assertEqual((row["count"], row["extra_nm"]), (1, 210))
        self.assertEqual(clearance.assess(a, a, (-1, 0), (False, False))["count"], 0)

    def test_no_success_retains_the_last_candidate(self):
        box = [(500, 500, 1500, 1500)]
        scan = {
            "rectangles": box,
            "passes": [
                [i, j, 0, 1, 1_000_000, 1_000_010]
                for i, j in product(range(4), range(2))
            ],
        }
        _, (row, chosen) = edge.search({str(m): scan for m in edge.SEEDS}, [], box, 10)
        self.assertEqual((row["edge_nm"], chosen), (105, box))
