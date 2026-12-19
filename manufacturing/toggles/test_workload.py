"""Native evaluator regression against independent rational samples."""

import itertools
import struct
import subprocess
import tempfile
import unittest
from fractions import Fraction as Q
from pathlib import Path

from . import forms, ranking, workload
from .test_forms import tiny


class FixedPoint(unittest.TestCase):
    def test_chooser(self):
        self.assertEqual(ranking.choose([(0, 1), (2, 3), (4, 8)]), (0,))
        self.assertEqual(ranking.choose([(3, 3), (3, 3), (4, 5)]), (0, 1))
        self.assertIsNone(ranking.choose([(1, 2), (2, 3)]))
        self.assertIsNone(ranking.choose([(1, 2), (1, 2)]))
        self.assertRaises(ValueError, ranking.choose, [(2, 1)])
        self.assertRaises(ValueError, ranking.blend, [], 17)

    def test_known_split(self):
        learn = workload.words("train")
        blind = workload.words("test")
        self.assertEqual(len(learn), 16568)
        self.assertEqual(len(blind), 48968)
        self.assertEqual(sorted(learn + blind), list(range(65536)))
        self.assertEqual(sum(workload.flips(k) == 0 for k in learn), 66)
        self.assertEqual(sum(workload.flips(k) == 1 for k in range(65536)), 2048)

    def test_native(self):
        # Each ordered two-wire combination, including both polarities and ties.
        states = list(itertools.product((0, 1), repeat=4))
        ids = [0, 1, 2, 3, 4, 5, 7, 8, 9, 14, 15, 16, 23, 31, 999, 65535]

        def packed(j):
            return sum(delta[j] << i for i, delta in zip(ids, states, strict=True))

        planes = {"X": (packed(0), packed(1)), "Y": (packed(2), packed(3))}
        m = tiny()
        shapes = forms.derive(m)
        self.assertNotEqual(shapes["full"][0, 1].denominator, 1)
        with tempfile.TemporaryDirectory() as tmp:
            exe = workload.executable(Path(tmp))
            raw, report = workload.scores(exe, planes, shapes, ids)
            self.assertEqual(report["rows"], 16)
            for row, (a, b, c, d) in zip(
                workload.ROW.iter_unpack(raw), states, strict=True
            ):
                x, y = b - a, d - c
                truth = Q(51, 13) * (x - y) ** 2 + y * y
                for pos, name in enumerate(forms.NAMES):
                    v = forms.evaluate(shapes[name], (x, y))
                    if name == "full":
                        self.assertEqual(v, truth)
                    scaled = v * workload.SCALE
                    self.assertLessEqual(row[pos], scaled)
                    self.assertGreaterEqual(row[pos + workload.K], scaled)
                    self.assertLessEqual(row[pos + workload.K] - row[pos], 3)
            count, block, _ = workload.coefficients(shapes)
            head = struct.pack("<III", 2, len(ids), count) + workload.stimulus(planes)
            valid = head + block + struct.pack("<16H", *ids)
            for broken in (
                b"",
                valid[:-1],
                valid + b"x",
                valid[:-2] + b"\x00\x00",
                head + b"\x02\x00" + valid[len(head) + 2 :],
                head + block[:12] + b"\x02" + block[13:] + valid[-32:],
            ):
                result = subprocess.run(
                    [exe], input=broken, capture_output=True, check=False
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn(b"Invalid input", result.stderr)
            bad = {
                name: {
                    (0, 0): Q(2**62, workload.SCALE),
                    (1, 1): Q(2**62, workload.SCALE),
                }
                for name in forms.NAMES
            }
            self.assertRaises(ValueError, workload.coefficients, bad)

    def test_observe_no_heldout_labels_during_fit(self):
        # Import locally so preparation of the workload has no scoring side effects.
        from unittest.mock import patch

        from . import fitting

        with patch.object(fitting, "PIN", None):
            self.assertRaises(ValueError, fitting.verify_seal)
            with tempfile.TemporaryDirectory() as tmp:
                self.assertRaises(
                    ValueError, workload.generate, "four", "test", Path(tmp)
                )


if __name__ == "__main__":
    unittest.main()
