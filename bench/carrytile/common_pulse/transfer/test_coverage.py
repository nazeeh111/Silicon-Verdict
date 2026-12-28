"""Boundary examples, full recheck and small exact oracles for the floor study."""

from itertools import combinations
from json import loads
from unittest import TestCase

from . import balance, coverage, protect, study, verify


class Boundaries(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = study.table("both")
        cls.pair = [cls.table[i, 0, 0] for i in (1, 4)]

    def test_certificates(self):
        observed = coverage.compute()
        self.assertEqual(study.encode(observed), coverage.RECORD.read_bytes())
        self.assertEqual([r["last_ps"] for r in observed["thresholds"]],
                         [110, 71, 139, 95, 54, 35])
        for item, divisor in zip(observed["thresholds"][1::2], (32, 64, 32), strict=True):
            end, next_one = item["bounds"]
            self.assertEqual(int(end["best_minimum"]), 2**62)
            self.assertEqual(int(next_one["best_minimum"]), 2**65 // divisor)
            self.assertEqual(next_one["clock_ps"] - end["clock_ps"], 1)

    def test_fast_windows(self):
        def shared(g):
            spans = [study.grid.windows(row, g, 25) for row in self.pair]
            return max(a for a, _ in spans), min(b for _, b in spans)

        self.assertEqual([v["weight"] for v in self.pair], [2**62] * 2)
        self.assertEqual(shared(71), (30251, 30251))
        self.assertEqual(shared(72), (30252, 30250))
        self.assertEqual(shared(35), (30215, 30287))
        self.assertEqual(shared(36), (30216, 30286))
        self.assertEqual(study.grid.windows(self.pair[0], 95, 25), (30226, 30227))
        self.assertEqual(study.grid.windows(self.pair[0], 96, 25), (30227, 30226))

    def test_equality_and_one_picosecond_shortfall(self):
        # g=35, radius including model error 60 ps. A 71 ps interval
        # allows two requests. A slow threshold equality excludes the last.
        a = {"threshold_fs": [30000000, 30191001], "ordinal": -1}
        b = {"threshold_fs": [30000000, 30191000], "ordinal": -1}
        for item, stop, can_hit_twice in ((a, 30131, True), (b, 30130, False)):
            pulse = [30060, 30131]
            self.assertEqual(study.grid.windows(item, 35, 25), (30060, stop))
            self.assertEqual(study.separated(item, pulse, 35, 2), can_hit_twice)
            self.assertEqual(verify.score({"period": item["threshold_fs"]}, pulse, 35, 2),
                             can_hit_twice)
        with self.assertRaises(ValueError):
            protect.coverage([], [30060, 30130], 2, 35)

    def test_exhaustive_within_one_band(self):
        # Compare both algorithms to integer enumeration including shared
        # endpoints, overlap and situations with no feasible outcome.
        a = [(10, 17, 4), (17, 20, 1), (22, 27, 7)]
        b = [(11, 13, 8), (12, 18, 2), (17, 22, 5), (24, 26, 2)]
        for g in range(1, 6):
            delta = 2 * g + 1
            for hits, count in ((1, 1), (1, 2), (2, 2)):
                def tally(points):
                    return min(sum(w for lo, hi, w in slots
                                   if sum(lo <= t <= hi for t in points) >= hits)
                               for slots in (a, b))

                expected = max(tally(points) for points in combinations(range(10, 28), count)
                               if count == 1 or points[1] - points[0] >= delta)
                direct = balance.candidates((a, b), hits, count, delta)
                self.assertEqual(max((m for m, _, _ in direct), default=0), expected)
                records = [(x, y, side, w) for side, slots in enumerate((a, b))
                           for x, y, w in slots]
                sections = [(t, t, {i for i, (x, y, _, _) in enumerate(records) if x <= t <= y})
                            for t in range(10, 28)]
                choices = protect.choices((records, sections), g, hits)
                other = max((m for k, m in choices if k == count), default=0)
                self.assertEqual(other, expected)

    def test_sentinels_and_scope(self):
        for answer in (0, 1, 2, 649, 650):
            self.assertEqual(coverage.last_possible(lambda i: 1 if i <= answer else 0, 1), answer)
        for pair in ((1, 5), (2, 7), (0, 3)):
            with self.assertRaises(ValueError):
                coverage.upper(self.table, *pair, 25)
        problem = loads(coverage.RECORD.read_bytes())
        self.assertFalse(problem["device_tested"] or problem["approved"])
        self.assertEqual(problem["decision"], "HOLD")
