"""Negative controls and exhaustive checks for same-clock pass constraints."""

import json
import random
import unittest
from copy import deepcopy
from itertools import product

from . import controls, guards, reference
from . import schedule as s


class ControlTests(unittest.TestCase):
    @staticmethod
    def arm(fast, slow, limit):
        return guards.Limits(
            fast,
            slow,
            limit,
            (limit, limit + 100),
            (limit + 100, limit + 200),
            tuple(limit + 500 * i for i in range(16)),
        )

    def test_bounds(self):
        a = self.arm(100_000, 201_000, 99_000)
        self.assertTrue(a.passes(150, "targets"))
        self.assertFalse(a.passes(151, "targets"))
        self.assertEqual(a.window("targets"), (150, 150))
        self.assertEqual(a.snapshot(150)["slow_margin_fs"], 999)
        b = self.arm(100_000, 180_000, 400_000)
        self.assertEqual(
            guards.solve([guards.Test((a, b), 1, {})], "word", True), (0, (), [])
        )
        self.assertEqual(guards.solve([], "arithmetic", False), (0, (), []))

    def test_threshold_equality(self):
        sample = self.arm(99999, 220000, 100_000)
        self.assertTrue(sample.passes(150, "control"))
        self.assertFalse(sample.passes(150, "targets"))
        self.assertFalse(sample.passes(170, "control"))
        self.assertEqual(sample.snapshot(150)["taps_min"], 1)
        self.assertEqual(sample.snapshot(150)["taps_max"], 16)
        self.assertEqual(sample.snapshot(149)["taps_min"], 0)

    def test_grids(self):
        rng = random.Random(271)

        def trial():
            return self.arm(
                rng.randrange(10_000, 13_001),
                rng.randrange(110_000, 119_001),
                rng.randrange(8100, 15700),
            )

        for _ in range(24):
            group = [
                guards.Test((trial(), trial()), rng.randrange(1, 15), {})
                for _ in range(6)
            ]
            # Both coordinates of any positive point are between 60 and 68 ps.
            for level, same in product(guards.LEVELS, (True, False)):
                best, first = 0, ()
                for x, y in product(range(60, 69), repeat=2):
                    if same and x != y:
                        continue
                    score = 0
                    for item in group:

                        def passes(a, t, level=level):
                            requirements = [
                                a.fast,
                                a.control,
                                max(a.targets),
                                max(a.peaks),
                                max(a.taps),
                            ]
                            return (
                                max(requirements[: guards.LEVELS.index(level) + 1])
                                <= 1000 * t - 50_000
                                and a.slow > 1000 * t + 50_000
                            )

                        if passes(item.pair[0], x) and passes(item.pair[1], y):
                            score += item.mass
                    if score > best:
                        best, first = score, (x, y)
                self.assertEqual(guards.solve(group, level, same)[:2], (best, first))

    def test_changed_load(self):
        record = json.loads((s.ROOT / "results.json").read_bytes())
        case = record["panels"]["8/tt/encode"]["witnesses"]["common"]["case"]
        a = deepcopy(case["orders"][0])
        self.assertEqual(guards.command(case, a).control, 15)
        for key in ("setting", "registers", "targets"):
            b = deepcopy(a)
            if key == "setting":
                b[key] ^= 16
            else:
                b[key][0] ^= 1
            with self.assertRaises(ValueError):
                guards.command(case, b)

    def test_bindings(self):
        data, known = reference.read()
        key = "carrytile-f8-tt"
        for bad in ("peak", "taps", "missing"):
            view = deepcopy(known)
            if bad == "peak":
                view[key]["bypass"][0]["rise"]["peak_fs"][0] += 1
            elif bad == "taps":
                view[key]["taps_fs"]["rise"].reverse()
            else:
                del view[key]
            with self.assertRaises(ValueError):
                reference.validate(data, view)

    def test_later_clock(self):
        from . import retiming

        # Tick 150 alone works in arithmetic. A threshold just one fs
        # beyond nominal protection must force an entire extra ps.
        row = ((100_000, 90_000, 100_001, 101_000, 105_000), 200_001)
        group = [(7, 0, [row, row])]
        self.assertEqual(
            retiming.later(group, 2, 7),
            {"ticks": 1, "unshifted": 0, "delay_ps": 1, "requests_ps": [150, 151]},
        )
        self.assertEqual(retiming.recalc(group, 2, True), (0, [], []))
        self.assertIsNone(retiming.later([], 2, 0)["delay_ps"])
        with self.assertRaisesRegex(ValueError, "arithmetic enumeration"):
            retiming.later(group, 2, 6)

    def test_response_change(self):
        import tempfile
        from pathlib import Path

        from . import control_demo as demo

        with tempfile.TemporaryDirectory() as root:
            out = Path(root).resolve()
            for f in ("record.json", "pins.bin.z"):
                (out / f).write_bytes((demo.PATH / f).read_bytes())
            with (out / "pins.bin.z").open("ab") as f:
                f.write(b"x")
            with self.assertRaisesRegex(ValueError, "pins inventory"):
                demo.run(out, False, False)

    def test_clean_controls(self):
        doc = json.loads((s.ROOT / controls.FILE).read_bytes())
        for segment in doc["panels"].values():
            for kind in ("common", "separate"):
                row = segment[kind]
                self.assertEqual(row["arithmetic"], row["control"])
                self.assertEqual(row["taps"]["mass"], 0)
        row = doc["panels"]["8/tt/0"]["common"]
        self.assertEqual(row["targets"]["mass"], 2**56)
        self.assertEqual(row["targets"]["ticks_ps"], [44978, 44978])
        self.assertEqual(row["word"]["ticks_ps"], [45007, 45007])
        self.assertEqual(row["targets"]["original_optima"]["ticks"], 0)

    def test_reported_coverage(self):
        panels = json.loads((s.ROOT / controls.FILE).read_bytes())["panels"]
        rows = [
            line.split("|")[1:-1]
            for line in (s.ROOT / "controls.md").read_text().splitlines()
            if line.startswith("| ")
            and len(line.split("|")) == 9
            and line.split("|")[1].strip().isdigit()
        ]
        self.assertEqual(len(rows), 9)
        for cells in rows:
            w, name, *fractions = [v.strip() for v in cells]
            corner = {"Fast": "ff", "Typical": "tt", "Slow": "ss"}[name]
            key = f"{w}/{corner}/0"
            choice = panels[key]
            matched = [choice["common"]["arithmetic"]["fraction"]]
            for kind in ("common", "separate"):
                for level in ("targets", "word"):
                    matched.append(choice[kind][level]["fraction"])
                    if w != "0":
                        self.assertEqual(
                            choice[kind][level]["mass"],
                            panels[f"{w}/{corner}/1"][kind][level]["mass"],
                        )
            self.assertEqual(fractions, matched)

    def test_published_scope(self):
        output = json.loads((s.ROOT / controls.FILE).read_bytes())
        self.assertEqual(output["population"], 2**65)
        self.assertEqual(output["measurements"], 0)
        self.assertIs(output["approved"], False)
        self.assertIs(output["physical"], False)
        self.assertEqual(output["decision"], "HOLD")
        self.assertEqual(len(output["panels"]), 18)


if __name__ == "__main__":
    unittest.main()
