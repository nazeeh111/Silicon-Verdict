"""Reject edits outside the registered intervention and false precision at ties."""

import unittest
from collections import Counter
from decimal import Decimal as D

from .. import independent, metric
from . import decision, decks, run


def data(gap, interval=None, single=True):
    return {
        "gap_fs": gap,
        "bracket_fs": interval or [gap - 5, gap + 5],
        "single": single,
    }


class Resolution(unittest.TestCase):
    def test_boundary(self):
        old = "R1 a b 5\nC2 b 0 0.10p\nC3 b 0 0.10p\nC4 c 0 0.20p\nC5 a 0 1p"
        new = old.replace("0.10p", "0.12p").replace("0.20p", "0.24p")
        parts = {
            "omitted_pin": Counter({("b", D(".1")): 2}),
            "cut_to_ground": Counter({("c", D(".2")): 1}),
        }
        meta = {
            "counts": {"omitted_pin": 2, "cut_to_ground": 1},
            "cap_pf": {"omitted_pin": ".2", "cut_to_ground": ".2", "ground": "1"},
            "boundary_scale": "1",
        }
        after = {
            **meta,
            "boundary_scale": "1.2",
            "cap_pf": {"omitted_pin": ".24", "cut_to_ground": ".24", "ground": "1"},
        }
        decks.audit(old, new, "1.2", parts, meta, after)
        for edit in (
            new.replace("0.12p", "0.10p", 1),
            new.replace("C4 c", "C4 b"),
            new.replace("a b 5", "a b 9"),
            new.replace("1p", "1.2p"),
            new.replace("0.24p", "0.26p"),
        ):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                decks.audit(old, edit, "1.2", parts, meta, after)

    def test_integration(self):
        self.assertEqual(
            len({h for load in decks.LOADS for h in run.expected(load).values()}), 12
        )
        with self.assertRaises(ValueError):
            decks.cases("slow")
        with self.assertRaises(ValueError):
            decks.request("nominal", {})
        self.assertEqual(independent.STEP_FS["one"], 1000)
        self.assertEqual(independent.STEP_FS["half"], 500)

    def test_grid_decision(self):
        a = data(-1050)
        self.assertEqual(decision.resolve(a, data(-1000))["sign"], -1)
        for v in (
            data(1000),
            data(-1000, [-2000, 0]),
            data(-1000, [-2000, 100]),
            data(-700),
            data(-1000, single=False),
            data(0),
        ):
            self.assertEqual(decision.resolve(a, v)["sign"], 0)
        self.assertEqual(decision.resolve(data(8), data(11))["sign"], 0)
        self.assertEqual(decision.resolve(data(9), data(12))["sign"], 1)
        self.assertEqual(decision.resolve(data(900, [0, 1000]), data(960))["sign"], 1)

    def test_subtraction(self):
        trace = {
            "summary": {
                "endpoints": {
                    "61": {"last_delay_fs": 800, "directions": [1]},
                    "31": {"last_delay_fs": 920, "directions": [0]},
                }
            },
            "brackets_fs": {"61": [[1300, 1800]], "31": [[1800, 2300]]},
        }
        self.assertEqual(decision.contrast(trace, (61, 31)), data(-120, [-1000, 0]))
        self.assertEqual(decision.contrast(trace, (31, 61)), data(120, [0, 1000]))

    def test_change(self):
        self.assertEqual(decision.classify([1, -1, 0]), "sensitive")
        self.assertEqual(decision.classify([1, 1, 1]), "stable")
        self.assertEqual(decision.classify([-1, -1, 0]), "unresolved")
        with self.assertRaises(ValueError):
            decision.classify([-1, -1])

    def test_reader(self):
        # Artificial slopes in integer fs. Test the grid boundary with a known result.
        for grid, step in (("one", 1000), ("half", 500)):

            def sample(t, step=step):
                x = min(1.0, max(0.0, (t - 975000) / 50000))
                return [
                    t * 1e-15,
                    1.2 * (1 - x),
                    *(1.2 * float(t >= 3000000 + j * step) for j in range(6)),
                ]

            rows = [sample(t) for t in range(0, 15000001, step)]
            a = metric.reduce_trace(rows, "tt", 32, grid)
            raw = "".join(" ".join(f"{x:.12e}" for x in row) + "\n" for row in rows)
            b, brackets = independent.decimal_read(raw, "tt", 32, grid)
            self.assertEqual(a, b)
            self.assertEqual(brackets["29"], [[3000000 - step, 3000000]])
            self.assertEqual(b["endpoints"]["29"]["last_delay_fs"], 2000000 - step // 2)
            rows.pop(53)
            with self.assertRaises(ValueError):
                metric.reduce_trace(rows, "tt", 32, grid)


if __name__ == "__main__":
    unittest.main()
