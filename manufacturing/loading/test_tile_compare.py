"""Adversarial checks of the paired fill comparison and a raw-count cross-check."""

import copy
import csv
import gzip
import io
import json
import unittest
from collections import Counter
from fractions import Fraction

from manufacturing.panels import extract
from manufacturing.records import formatted

from . import check_carry
from . import tile_compare as tile


def input_rows(mode):
    root = check_carry.STORE / mode
    exact = gzip.decompress((root / "exact.csv.gz").read_bytes()).decode()
    return {
        r["net"]: (Fraction(r["bare"]), Fraction(r["filler"]))
        for r in csv.DictReader(io.StringIO(exact))
        if r["data"] == "1"
    }


def summary(mode):
    return json.loads((check_carry.STORE / mode / "summary.json").read_bytes())


class Censuses(unittest.TestCase):
    def test_independent(self):
        # Use multiplication of signed differences directly. Ignore saved signs,
        # change columns and path summaries. Do not use the project CSV reader.
        report = json.loads(tile.RESULT.read_bytes())
        self.assertEqual(set(report["layouts"]), set(tile.ORDER))
        matched = Counter()
        for mode in tile.ORDER:
            first = input_rows("manual-" + mode)
            other = input_rows("strict-" + mode)
            self.assertEqual(first.keys(), other.keys())
            n = Counter()
            opposite = set()
            for key, (a, b) in first.items():
                c, d = other[key]
                self.assertEqual(a, c)
                if (b - a) * (d - c) < 0:
                    opposite.add(key)
                n["zero_change"] += (b == a) != (c == d)
                n["count"] += 1
            n["opposite"] = len(opposite)
            observed = report["layouts"][mode]
            for field, count in n.items():
                self.assertEqual(observed["populations"]["data"][field], count)
            matched.update(n)
            paths = summary("manual-" + mode)["terminals"]["examples"]
            self.assertEqual(paths.keys(), observed["examples"].keys())
            for q, rows in paths.items():
                a = set(rows["default"]["nets"])
                b = set(rows["neural"]["nets"])
                raw = observed["examples"][q]["populations"]
                self.assertEqual(raw["union"]["opposite"], len(opposite & (a | b)))
                self.assertEqual(raw["shared"]["opposite"], len(opposite & a & b))
                self.assertEqual(
                    raw["direct_only"]["opposite"], len(opposite & (a - b))
                )
                self.assertEqual(
                    raw["neural_only"]["opposite"], len(opposite & (b - a))
                )
        self.assertEqual(
            dict(matched), {"count": 2801, "opposite": 303, "zero_change": 257}
        )
        for k, count in matched.items():
            self.assertEqual(report["pooled"]["data"][k], count)

    def test_bound_controls(self):
        bands = {
            "bare_lo": 7,
            "bare_hi": 10,
            "filler_lo": 11,
            "filler_hi": 12,
            "filler_change_lo": 1,
            "filler_change_hi": 5,
        }
        self.assertEqual(tile.interval(bands), "higher")
        for k, value in bands.items():
            with self.assertRaisesRegex(ValueError, "bound"):
                tile.interval({**bands, k: value + 1})
        t = Fraction(1, 10**130)
        test = {
            "x": ((t, -t), ("higher", "open")),
            "y": ((0, 1), ("equal", "higher")),
            "z": ((-1, 1), ("lower", "higher")),
        }
        s = tile.tabulate(test)
        self.assertEqual(
            (s["opposite"], s["opposite_certified"], s["zero_change"]), (2, 1, 1)
        )
        with self.assertRaisesRegex(ValueError, "wrong enclosure"):
            tile.tabulate({"x": ((t, -t), ("lower", "open"))})

    def test_controls(self):
        a = summary("manual-carrytile")
        b = summary("strict-carrytile")
        orig = tile.shared_record([a, b])
        for name in orig["identity"]:
            changed = copy.deepcopy(a)
            changed["terminals"]["identity"][name] = "0" * 64
            with self.assertRaisesRegex(ValueError, "correspondence"):
                tile.shared_record([changed, b])
        changed = copy.deepcopy(a)
        changed["terminals"]["examples"]["FFFFFFFF"]["neural"]["nets"].pop()
        with self.assertRaisesRegex(ValueError, "correspondence"):
            tile.shared_record([changed, b])
        with self.assertRaisesRegex(ValueError, "outside"):
            tile.path_populations(orig["examples"]["FFFFFFFF"], set())
        x, y = [
            json.loads((extract.stage(m)[1] / "response.json").read_bytes())
            for m in ("manual-carrytile", "strict-carryfliptile")
        ]
        with self.assertRaisesRegex(ValueError, "placements"):
            tile.paired.headers(x, y)
        self.assertEqual(formatted(a), formatted(summary("manual-carrytile")))


if __name__ == "__main__":
    unittest.main()
