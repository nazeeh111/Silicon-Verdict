"""Structural negative controls, exact small cases and independent accounting."""

import csv
import json
import unittest
import zlib
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import product

from asic.carryline import symbolic
from manufacturing.records import digest

from . import direction_audit as audit
from . import directional as d
from . import pin_logic as logic
from . import pin_support as scores
from .pin_sample import Packed, stimuli


class Boundaries(unittest.TestCase):
    def test_exhaust_small_words_and_both_directions(self):
        space = symbolic.Space()
        prefix = list(logic.class_roots(space))
        for j, c, initial in product(range(5), (0, 1), (0, 1)):
            active = logic.endpoint(space, c, j, initial)
            for a, q in product(range(32), repeat=2):
                old = ((a + q + c) >> j) & 1
                new = ((a + q + 1 - c) >> j) & 1
                assignment = symbolic.interleave(a, q)
                self.assertEqual(
                    space.evaluate(active, assignment),
                    int(old == initial and old != new),
                )
                if j == 0 and not c and not initial:
                    which = [
                        k
                        for k, root in enumerate(prefix)
                        if space.evaluate(root, assignment)
                    ]
                    self.assertEqual(which, [((a + q) ^ (a + q + 1)).bit_length() - 1])

    def test_partial_and_correlated_selections(self):
        # Two candidate paths share a controlling bit. The joint fixed mass
        # is 1/2 rather than the 1/4 obtained by multiplying marginals.
        s = symbolic.Space()
        bit = s.a[0]

        def path(fs, k, root):
            return logic.Slot(fs, k, 0, (1, 1, root, root))

        a, b = path(390000, 1, bit), path(260000, 1, bit)
        ax, bx = path(60000, 0, 1), path(150000, 0, 1)
        u = 2**63
        result, _ = logic.metrics(s, 1, [[a, ax], [b, bx]], (a, b), 3, 1, 130000)
        self.assertEqual(result["fixed"], u)
        self.assertEqual(result["changed"], u)
        self.assertEqual(result["rankable"], 2 * u)
        self.assertEqual(result["strict"], u)
        self.assertEqual(result["sum"], 40000 * u)
        self.assertEqual(result["loss_sum"], 90000 * u)
        self.assertEqual(result["old_sum"], 260000 * u)
        result, _ = logic.metrics(s, 1, [[a], [b, bx]], (a, b), 3, 1, 130000)
        self.assertEqual(result["rankable"], u)
        self.assertEqual(result["changed"], 0)
        reverse = path(260000, 1, s.neg(bit))
        result, _ = logic.metrics(s, 1, [[a], [reverse]], (a, reverse), 3, 1, 130000)
        self.assertEqual(result["rankable"], 0)
        self.assertIsNone(scores.summarize(result)["mean_gap_fs"])

    def test_earlier_larger_index_wins_equal_period(self):
        s = symbolic.Space()
        a = logic.Slot(10, 1, 1, (1, 1, 1, 1))
        b = logic.Slot(10, 0, 0, (1, 1, 1, 1))
        self.assertEqual(logic.winners(s, 1, [a, b], 3), [(a, 1)])

    def test_masked_arc_cannot_explain_cofactor_failure(self):
        space = symbolic.Space()
        # A changing input of a masked gate passes the cofactor screen.
        levels = [symbolic.Level(0, 1, 0), symbolic.Level(0, 0, 1)]

        def detail(cell, rejected, allowed):
            return (
                cell,
                "B1",
                "sg13cmos5l_a21oi_1",
                0,
                1,
                ("A1", "A2"),
                levels,
                rejected,
                1,
                allowed,
            )

        details = [detail("masked", [(1, 1)], 1), detail("exposed", [(1, 0)], 0)]
        for criterion, expected in [("stable", "masked"), ("cofactor", "exposed")]:
            reason = logic.first_failure(
                space, None, None, {"source_path": []}, 0, details, criterion
            )
            self.assertEqual(reason["instance"], expected)

    def test_equal_times_do_not_bind_different_pins(self):
        source = {
            k: audit.Score(*v, "original")
            for k, v in audit.original()[d.LAYOUTS[0], "tt"].items()
        }
        other = source.copy()
        key = next(iter(other))
        other[key] = source[key]._replace(path="changed")
        with self.assertRaisesRegex(ValueError, "time or path"):
            scores.matching_paths(source, other)

    def test_no_reference_attrition(self):
        cases = [stimuli(c) for c in (0, 1)]
        self.assertEqual(sum(k for _, k in cases), 4096)
        for words, n in cases:
            self.assertEqual(len(words) - n, 99)
            self.assertEqual(
                {(a ^ q) for a, q in words[n:]}, {(1 << k) - 1 for k in range(33)}
            )


class Checks(unittest.TestCase):
    def test_detect_pin_faults(self):
        logic.libraries()
        mode = "carrytile-matched"
        doc, net = logic.graph(mode)
        streams = audit.load(mode, "tt")[1][0]
        r = json.loads(streams["lane_0_rise_fall.json"])["checks"][0]
        j = doc["registers"]["state"].index(r["endpoint"][:-2])
        s = symbolic.Space()
        signals = net.evaluate(s, "rise", False, width=64)
        simulation = Packed(net, 0)
        roots, _ = logic.stage(s, net, signals, r, j, 0, 1)
        sample = simulation.verify(s, r["source_path"], roots)
        self.assertEqual(len(sample), 4)
        with self.assertRaisesRegex(ValueError, "independent interval"):
            simulation.verify(s, r["source_path"], (0, *roots[1:]))
        with self.assertRaisesRegex(ValueError, "endpoint polarity"):
            logic.stage(s, net, signals, r, j, 0, 0)
        location = next(p for p in r["source_path"] if p["pin"] == "delay_112/X")
        location["pin"] = "delay_111/X"
        with self.assertRaisesRegex(ValueError, "nonadjacent|disconnected"):
            logic.stage(s, net, signals, r, j, 0, 1)

    def test_published(self):
        report = json.loads((logic.HOME / "support.json").read_bytes())
        self.assertFalse(report["physical"] or report["approved"])
        self.assertEqual(report["decision"], "HOLD")

        def table(name, key):
            raw = zlib.decompress((logic.HOME / name).read_bytes())
            self.assertEqual(digest(raw), report[key])
            return list(csv.DictReader(raw.decode("ascii").splitlines()))

        paths = table("paths.csv.z", "path_rows_sha256")
        classes = table("classes.csv.z", "class_rows_sha256")
        self.assertEqual((len(paths), len(classes)), (3072, 3168))
        counts = defaultdict(Counter)
        for row in paths:
            data = [int(row[x]) for x in logic.LEVELS]
            bench = [int(row["sample_" + x]) for x in logic.LEVELS]
            self.assertEqual(data[0], 1 << (63 - int(row["bit"])))
            self.assertEqual(data, sorted(data, reverse=True))
            self.assertEqual(bench, sorted(bench, reverse=True))
            for key, num in zip(logic.LEVELS, data, strict=True):
                if num == 0:
                    self.assertEqual(int(row["sample_" + key]), 0)
                if num == data[0]:
                    self.assertEqual(int(row["sample_" + key]), bench[0])
        for row in classes:
            group = row["layout"], row["corner"], row["screen"]
            for field in scores.NUMBERS:
                counts[group][field] += int(row[field])
            self.assertEqual(
                int(row["fixed"]) + int(row["changed"]), int(row["rankable"])
            )
            self.assertEqual(int(row["total"]), 1 << max(32, 63 - int(row["k"])))
            self.assertLessEqual(int(row["fixed_visible"]), int(row["fixed"]))
        self.assertEqual(len(counts), 48)
        for (m, c, key), total in counts.items():
            saved = report["layouts"][m][c]["screens"][key]["all"]
            self.assertEqual(total["total"], 2**65)
            self.assertEqual(
                Fraction(saved["fixed_fraction"]), Fraction(total["fixed"], 2**65)
            )
            self.assertEqual(
                Fraction(saved["mean_gap_fs"]),
                Fraction(total["sum"], total["rankable"]),
            )
            self.assertEqual(
                Fraction(saved["mean_excess_fs"]),
                Fraction(total["loss_sum"], total["rankable"]),
            )


if __name__ == "__main__":
    unittest.main()
