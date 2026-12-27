"""Check each experiment against both source locks and numerical definitions."""

import json
import tempfile
import unittest
from pathlib import Path

from manufacturing.records import digest

from . import counterpart as trial


class Controls(unittest.TestCase):
    def test_registered_pair(self):
        self.assertEqual(trial.manifest(), trial.LOCK.read_bytes())
        inputs = json.loads(trial.LOCK.read_bytes())["inputs"]
        self.assertEqual(len(inputs), 6)
        with tempfile.TemporaryDirectory() as tmp:
            for mode in trial.MODES:
                dst = Path(tmp).resolve() / mode
                trial.write(mode, dst)
                root, key, desired = trial.parent(mode)
                earlier = root.files(key)
                hashes = {
                    str(f.relative_to(dst)): digest(f.read_bytes())
                    for f in dst.rglob("*")
                    if f.is_file()
                }
                self.assertEqual(hashes, inputs[mode]["files"])
                changed = [
                    n
                    for n, t in earlier.items()
                    if t.encode() != (dst / n).read_bytes()
                ]
                self.assertEqual(changed, ["src/config.json"])
                config = json.loads((dst / changed[0]).read_bytes())
                self.assertEqual(config.pop("PL_TARGET_DENSITY_PCT"), desired)
                previous = json.loads(earlier[changed[0]])
                self.assertEqual(previous.pop("PL_TARGET_DENSITY_PCT"), 158 - desired)
                self.assertEqual(config, previous)
                self.assertIn(root.SIGNATURE, (dst / "test/xunit.py").read_text())
                with self.assertRaises(FileExistsError):
                    trial.write(mode, dst)

    def test_prediction_equations(self):
        for case, expected in zip(
            trial.CASES, ((-7, 2), (2, -7), (3, -6)), strict=True
        ):
            a, b = expected
            self.assertEqual(
                trial.forecast(case, -7, 2, 3),
                {
                    "original": -14,
                    "control": 2 * a,
                    "placement": 2 * b,
                    "midpoint": a + b,
                },
            )
        for mode, row in json.loads(trial.LOCK.read_bytes())["inputs"].items():
            order, case = trial.split(mode)
            for corner, twice in row["forecast_twice_fs"].items():
                x, y, z = trial.SEEN[order][corner]
                self.assertEqual(twice["original"], x + x)
                self.assertEqual(
                    twice["control"] // 2,
                    {"d82": x, "76-tagged": y, "76-matched": z}[case],
                )
                self.assertEqual(
                    twice["midpoint"],
                    x + y + (2 * (z - y) if case == "76-matched" else 0),
                )
        with self.assertRaises(ValueError):
            trial.split("carrytile-tagged")


if __name__ == "__main__":
    unittest.main()
