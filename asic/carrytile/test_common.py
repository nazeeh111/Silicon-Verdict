"""Exhaust tiny adders and corrupt real path evidence."""

import gzip
import json
import unittest
from collections import Counter

from . import check_common as reader
from . import common_input as score


class Simultaneous(unittest.TestCase):
    def test_partition(self):
        for width in range(1, 9):
            words = Counter()
            for a in range(1 << width):
                for q in range(1 << width):
                    count = 0
                    v = a ^ q
                    while v & 1:
                        count += 1
                        v >>= 1
                    words[count] += 1
                    for c in (0, 1):
                        matched = {
                            (b, t)
                            for b in range(width)
                            for t in (0, 1)
                            if score.active(count, b, c, t)
                        }
                        self.assertEqual(matched, reader.add(a, q, c, width))
            self.assertEqual(
                dict(words), {k: score.frequency(k, width) for k in range(width + 1)}
            )

    def test_decision(self):
        for u in (None, -50001, -50000, 0, 50000, 50001):
            for v in (None, -50001, -50000, 0, 50000, 50001):
                self.assertEqual(reader.decision(u, v), score.compare(u, v))
        self.assertEqual(score.compare(-50000, 50001), "unresolved")
        self.assertEqual(score.compare(-50001, 50001), "first_then_second")

    def test_partial_class(self):
        lane = {"paths": [{"stable": "partial"}]}
        self.assertEqual(score.conditioned([lane] * 4, True), {"indeterminate": True})

    def test_observed(self):
        d = json.loads(
            gzip.decompress((score.ROOT / "common-input.json.gz").read_bytes())
        )
        reader.audit(d)
        v = d["results"]["carrytile"]["tt"]
        classes = {(c, k): reader.inputs(k, c) for c in (0, 1) for k in range(33)}
        frames = [
            reader.traces("carrytile", m, "tt") for m in ("carrytile", "carryfliptile")
        ]
        test = v["strict"]["classes"][-1]
        for key in (1, 2, 3, 4, 5, 6, 7, 8):
            old = test[key]
            test[key] = 0 if key != 3 else "second_both"
            with self.subTest(key=key), self.assertRaises(ValueError):
                reader.one(v, frames, reader.ORIENTATIONS["carrytile"], True, classes)
            test[key] = old
