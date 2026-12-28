"""Validate the registered trial panel and forecast independently of routing."""

import json
import tempfile
import unittest
from fractions import Fraction
from itertools import product
from pathlib import Path

from manufacturing.records import digest

from .. import mapping
from .. import replay as reader
from . import forecast as f
from . import stage


class Registered(unittest.TestCase):
    def test_training_criterion(self):
        # A piecewise linear loss reaches a boundary or a residual root.
        doc = f.recorded()
        values, _ = f.inputs()
        rows = list(f.training(values))
        self.assertEqual(len(rows), 4 * 66)
        self.assertEqual(sum(p for _, _, _, p in rows), 4 * (1 << 65))
        knots = {Fraction(0), Fraction(1)}
        for x, y, z, _ in rows:
            if x != y:
                a = Fraction(z - y, x - y)
                if 0 < a < 1:
                    knots.add(a)

        def loss(t):
            return sum(p * abs(t * x + (1 - t) * y - z) for x, y, z, p in rows)

        _, best = min((loss(t), t) for t in knots)
        self.assertEqual(best, Fraction(doc["coefficient"]))
        self.assertEqual(best, 0)
        self.assertEqual(f.fit([(1, 0, 0, 1), (1, 0, 1, 1)]), 0)
        self.assertEqual(f.fit([(4, 2, 3, 10), (4, 2, 5, 1)]), Fraction(1, 2))

    def test_independent_volume(self):
        for k in range(33):
            p = 2**32 if k == 32 else 2**32 * 2 ** (31 - k)
            self.assertEqual(f.weight(k), p)
        self.assertEqual(f.weight(31), f.weight(32))
        self.assertEqual(2 * sum(f.weight(k) for k in range(33)), 1 << 65)
        doc = f.recorded()
        self.assertEqual(len(doc["predictions"]), 6)
        for row in doc["predictions"].values():
            self.assertGreater(row["matched_peak_gap_fs"], 50000)
            self.assertEqual(set(row["population_gap_fs"]), set(f.METHODS))
            self.assertTrue(
                all(Fraction(x) < 0 for x in row["population_gap_fs"].values())
            )

    def test_project_identity_and_ineligible_names(self):
        raw = stage.LOCK.read_bytes()
        self.assertEqual(stage.manifest(), raw)
        lock = json.loads(raw)
        self.assertIs(lock["approved"], False)
        self.assertEqual(lock["decision"], "HOLD")
        self.assertEqual(lock["signature"], "PASS trials=2906 checks=227896 guards=18")
        self.assertEqual(len(lock["inputs"]), 6)
        for label in (
            "carrytile-8",
            "carrytile-f08",
            "carrytile-f4",
            "../carrytile-f0",
        ):
            with self.assertRaises(ValueError):
                stage.split(label)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp).resolve() / "check"
            stage.stage("carryfliptile-f8", dest)
            with self.assertRaises(FileExistsError):
                stage.stage("carrytile-f8", dest)
            self.assertEqual(
                digest((dest / "src/project.v").read_bytes()),
                mapping.SOURCES["carryfliptile", 8],
            )

    def test_all_vectors_against_archived_pins(self):
        # Every stopped transaction in the checker comes from the exact
        # same operand as the registered scan, including both raw loads.
        for m, w in product(reader.ORDERS, reader.WIDTHS):
            name = m + "-" + str(w)
            data, _ = reader.capture(reader.RECORDS / name, "rtl", m, w)
            vec = stage.vectors(m, w)
            self.assertEqual(len(vec), reader.SIZE + 2)
            for i, (a, x, y, c, ctrl) in enumerate(vec[2:]):
                pre = data[i * 108 : i * 108 + 27]
                self.assertEqual(
                    pre[:8], x.to_bytes(4, "little") + y.to_bytes(4, "little")
                )
                self.assertEqual(pre[16:20], a.to_bytes(4, "little"))
                self.assertEqual(pre[20:22], bytes([0xA4 + c, ctrl]))
            # Generated checker includes the two identity probes as well.
            built = stage.files(f"{m}-f{w}")
            self.assertEqual(built["test/tb.sv"].count(b"        stopped(32'h"), 1818)
            self.assertIn(stage.SIGNATURE.encode(), built["test/xunit.py"])


if __name__ == "__main__":
    unittest.main()
