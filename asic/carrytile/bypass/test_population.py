"""Verify the direction model by direct integer addition and exhaustive small widths."""

import csv
import hashlib
import io
import json
import unittest
from collections import Counter
from fractions import Fraction
from itertools import product

from . import population as pop


def direct(width, a, q, c, lanes):
    mask = (1 << width) - 1
    start = (a + q + c) & mask
    end = (a + q + 1 - c) & mask
    chosen = []
    for lane in lanes:
        valid = [
            t
            for t in lane
            if (start ^ end) & (1 << t.bit) and (start >> t.bit) & 1 == t.initial
        ]
        if not valid:
            return None
        chosen.append(max(valid, key=lambda t: (t.fs, t.bit)))
    exposed = all((q ^ end) & (1 << x.bit) for x in chosen)
    broadcast = exposed and all((end >> x.bit) & 1 == 1 - c for x in chosen)
    return chosen, bool(exposed), bool(broadcast)


class Visibility(unittest.TestCase):
    def test_exhaustive_counts(self):
        # All operand pairs and ordered positions, including equal indices.
        # Check visibility and bypass for each direction separately.
        for width in range(1, 6):
            n = 1 << width
            classes = Counter()
            hits = Counter()
            for a, q, c in product(range(n), range(n), (0, 1)):
                start, end = a + q + c, a + q + 1 - c
                stop = next(
                    (j for j in range(width) if (a >> j) & 1 == (q >> j) & 1), width
                )
                classes[stop, c] += 1
                changed = [j for j in range(width) if ((start ^ end) >> j) & 1]
                self.assertEqual(changed, list(range(min(width, stop + 1))))
                for j, k in product(changed, repeat=2):
                    checks = (1 << j) | (1 << k)
                    if (end ^ q) & checks == checks:
                        hits[stop, c, j, k] += 1
                        self.assertEqual(
                            all(((end >> t) & 1) == 1 - c for t in (j, k)),
                            j == k == stop,
                        )
            for (stop, c), count in classes.items():
                self.assertEqual(count, pop.population(width, stop))
                for j, k in product(range(min(stop + 1, width)), repeat=2):
                    self.assertEqual(hits[stop, c, j, k] << (1 if j == k else 2), count)

    def test_no_optimistic_fallback(self):
        lanes = ([pop.Path(7, 1, 1), pop.Path(7, 0, 1)], [pop.Path(6, 1, 1)])
        self.assertIsNone(pop.select(lanes, 0, 0))
        top = pop.select(lanes, 0, 2)
        self.assertEqual(top.a.bit, 1)
        self.assertEqual(top.positions, 1)
        self.assertFalse(pop.seen(top, 1))
        self.assertTrue(pop.seen(top, 2))

    def test_each_reported_class(self):
        path = pop.HOME / "population"
        raw = (path / "classes.csv").read_bytes()
        summary = json.loads((path / "summary.json").read_bytes())
        self.assertEqual(hashlib.sha256(raw).hexdigest(), summary["rows"])
        rows = list(csv.DictReader(io.StringIO(raw.decode())))
        self.assertEqual(len(rows), 792)
        self.assertEqual(
            len({(r["layout"], r["corner"], r["carry"], r["k"]) for r in rows}), 792
        )
        for r in rows:
            k, c = int(r["k"]), int(r["carry"])
            a = (1 << k) - 1
            lanes = pop.sources()[r["layout"], r["corner"], c, "arithmetic-0"]
            # Q=0 fixes every lower propagate bit through A. No prefix
            # rule is used to select a path in this independent reading.
            found = direct(32, a, 0, c, lanes)
            self.assertEqual(int(r["total"]), 2**32 * 2 ** max(0, 31 - k))
            if found is None:
                self.assertEqual(
                    (r["bit0"], r["bit1"], r["visible"], r["joint"]), ("", "", "0", "0")
                )
                continue
            pair = found[0]
            selector = 0
            for lane, p in enumerate(pair):
                self.assertEqual(
                    (
                        int(r[f"period{lane}_fs"]),
                        int(r[f"bit{lane}"]),
                        int(r[f"start{lane}"]),
                    ),
                    tuple(p),
                )
                selector += (((a + 1 - c) >> p.bit & 1) ^ (1 - c)) << lane
            self.assertEqual(int(r["selector"]), selector)
            denom = 2 if pair[0].bit == pair[1].bit else 4
            self.assertEqual(int(r["visible"]) * denom, int(r["total"]))
            expected = (
                r["visible"] if r["layout"].endswith("matched") or not selector else "0"
            )
            self.assertEqual(r["joint"], expected)

    def test_stream(self):
        doc = json.loads((pop.HOME / "population/summary.json").read_bytes())
        self.assertEqual(doc["physical"], False)
        payload = bytearray()
        sample = []
        for n in range(4096):
            h = hashlib.sha256(b"sv-visible-reference-v1/" + str(n).encode()).digest()
            payload += h[:8] + bytes([h[8] % 2])
            sample.append(
                (int.from_bytes(h[:4], "big"), int.from_bytes(h[4:8], "big"), h[8] % 2)
            )
        self.assertEqual(hashlib.sha256(payload).hexdigest(), doc["sample"])
        # Group directly by the changed bits. Avoid any k calculation.
        for layout, results in doc["layouts"].items():
            sign = -1 if "flip" in layout else 1
            for corner, result in results.items():
                sums = {
                    k: Counter()
                    for k in (
                        "sample",
                        "sample_visible",
                        "sample_weighted",
                        "sample_joint",
                    )
                }
                unranked = 0
                for a, q, c in sample:
                    lanes = pop.sources()[layout, corner, c, "arithmetic-0"]
                    outcome = direct(32, a, q, c, lanes)
                    if outcome is None:
                        unranked += 1
                        continue
                    pair, exposed, broadcast = outcome
                    gap = sign * (pair[0].fs - pair[1].fs)
                    choice = result["unconditional_gap_fs"]
                    penalty = (gap if choice <= 0 else 0) - min(0, gap)
                    for key, n in (
                        ("sample", 1),
                        ("sample_visible", int(exposed)),
                        (
                            "sample_weighted",
                            int(exposed) * 2 ** len({p.bit for p in pair}),
                        ),
                        (
                            "sample_joint",
                            int(exposed if layout.endswith("matched") else broadcast),
                        ),
                    ):
                        sums[key]["weight"] += n
                        sums[key]["loss"] += n * penalty
                        sums[key]["gap"] += n * gap
                        if (choice > 50000 and gap < -50000) or (
                            choice < -50000 and gap > 50000
                        ):
                            sums[key]["flip"] += n
                self.assertEqual(unranked, int(result["unranked"]["sample"]))
                g = result["groups"]
                self.assertEqual(g["exact"], g["exact_weighted"])
                for key, stats in sums.items():
                    n = stats["weight"]
                    self.assertEqual(str(n), g[key]["weight"])
                    for name, field in (
                        ("loss", "mean_excess_fs"),
                        ("gap", "mean_gap_fs"),
                        ("flip", "reversal_rate"),
                    ):
                        value = str(Fraction(stats[name], n)) if n else None
                        self.assertEqual(value, g[key][field])


if __name__ == "__main__":
    unittest.main()
