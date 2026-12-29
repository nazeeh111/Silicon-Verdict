"""Prove extremum, strict end, support and clearance checks on small test grids."""

import copy
import json
import random
import unittest
from collections import Counter
from itertools import product

from . import ties
from .ties import Band


class Ties(unittest.TestCase):
    def test_running_best_is_not_a_global_maximum(self):
        values = [
            Band(0, 5000, 2, 0, 1, 0),
            Band(4498, 5609, 1, 1, 1, 1),
        ]
        outcome = ties.summary(values, False)
        self.assertEqual(outcome["ticks"], 1)
        self.assertEqual(outcome["maximum"], 3)
        self.assertEqual(outcome["center_ps"], 5)
        self.assertEqual(outcome["max_extra_fs"], 0)
        self.assertEqual(outcome["higher_target_ticks"], 1)

    def test_adjacent_ties_keep_distinct_inputs(self):
        a = Band(4200, 6100, 4, 0, 0, 0)
        b = Band(6999, 8100, 4, 1, 0, 1)
        record = ties.summary([a, b], False)
        self.assertEqual(
            [(r["first_ps"], r["last_ps"]) for r in record["intervals"]],
            [(5, 6), (7, 8)],
        )
        self.assertEqual(record["higher_target_ticks"], 2)
        self.assertEqual(record["center_ps"], 5)
        self.assertEqual(record["max_extra_fs"], 800)
        balanced = ties.summary([a, b], True)
        self.assertEqual(balanced["ticks"], 2)
        self.assertEqual(balanced["center_ps"], 8)

    def test_integer_convention(self):
        request = {"k": 1, "c": 0, "orders": [{"targets": [1, 1]}, {"targets": [1, 1]}]}
        for high, want in ((200000, 0), (200001, 1), (201000, 1), (201001, 2)):
            band = ties.interval(([100000, high], [high, 100000]), 1, request)
            self.assertEqual(ties.summary([band], False)["ticks"], want)
        empty = ties.summary([], False)
        self.assertEqual(empty["ticks"], 0)
        self.assertIsNone(empty["center_ps"])
        self.assertEqual(empty["intervals"], [])

    def test_exhaust_small_intervals(self):
        rng = random.Random(0x1F2)
        for _ in range(128):
            items = [
                Band(
                    rng.randint(1, 9000),
                    rng.randint(1, 9000),
                    rng.randint(1, 7),
                    rng.randrange(3),
                    0,
                    0,
                )
                for _ in range(10)
            ]
            for balanced in (False, True):
                best = 0
                options = {}
                for t in range(1, 10):
                    used = [r for r in items if r.lo_fs <= t * 1000 <= r.hi_fs]
                    if not used:
                        continue
                    n = sum(r.mass * (2 ** (1 + r.k) if balanced else 1) for r in used)
                    extra = min(
                        min(t * 1000 - r.lo_fs, r.hi_fs - t * 1000) for r in used
                    )
                    options[t] = (n, extra)
                    best = max(n, best)
                data = ties.summary(items, balanced)
                winning = {t for t, (n, _) in options.items() if n == best}
                self.assertEqual(data["maximum"], best)
                self.assertEqual(data["ticks"], len(winning))
                self.assertEqual(
                    winning,
                    {
                        t
                        for r in data["intervals"]
                        for t in range(r["first_ps"], r["last_ps"] + 1)
                    },
                )
                if winning:
                    self.assertEqual(
                        (data["max_extra_fs"], -data["center_ps"]),
                        max((options[t][1], -t) for t in winning),
                    )

    def test_complete_public_panel(self):
        data = json.loads((ties.s.ROOT / "ties.json").read_bytes())
        self.assertEqual(data["measurements"], 0)
        self.assertIs(data["prospective"], False)
        census = Counter()
        for width, t in product((8, 32), ("ff", "tt", "ss")):
            answer = data["outcomes"][f"{width}/{t}/encode"]
            row = answer["uniform"]
            self.assertEqual(row["fraction"], "1/4")
            self.assertEqual(row["nonzero_length_ticks"], 0)
            self.assertEqual(row["higher_target_ticks"], 0)
            census["ticks"] += row["ticks"]
            census["balanced"] += int(answer["balanced"]["nonzero_length_ticks"] > 0)
            for span in row["intervals"]:
                self.assertEqual(span["by_minimum"], {"0": 1 << 63})
                self.assertEqual({k.split("/")[1] for k in span["by_class"]}, {"0"})
        self.assertEqual(census, {"ticks": 1992, "balanced": 5})
        timings = ties.s.read()[0]
        raw = ties.replay.rows(timings, 8, "tt", "encode")
        wanted = data["outcomes"]["8/tt/encode"]
        for key in ("first_ps", "last_ps", "max_extra_fs", "center_ps"):
            changed = copy.deepcopy(wanted)
            changed["uniform"]["intervals"][0][key] += 1
            with self.assertRaises(ValueError):
                ties.verify_dense(raw, changed)
