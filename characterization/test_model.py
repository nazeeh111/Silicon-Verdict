"""Small, adversarial offline tests. Python standard library except optional RC replay."""

import copy
import math
import unittest

from compare import checked_table, clipping, cross, selected
from guard import require_checks, strict
from library import HERE
from timing import Table, axis


class CheckGate(unittest.TestCase):
    def setUp(self):
        self.inputs = {"study.gds": "a" * 64, "tree.txt": "b" * 64, "chip.v": "c" * 64}
        self.receipt = {
            "domain": "experimental_routing",
            "foundry_signoff": False,
            "sha256": self.inputs["study.gds"],
            "inputs": self.inputs,
            "unmapped": 0,
            "opens": 0,
            "shorts": 0,
            "screen_errors": 0,
            "expected_nets": 2638,
            "observed_clusters": 2638,
            "probed": 13394,
            "metal_checks": {
                f"{k}_{s}": 0
                for k in (8, 19, 10, 29, 30, 49, 50)
                for s in ("width", "space", "area")
            },
        }
        require_checks(self.receipt, self.inputs)

    def test_missing_or_bad(self):
        for field in (
            "unmapped",
            "opens",
            "shorts",
            "screen_errors",
            "expected_nets",
            "observed_clusters",
            "probed",
        ):
            for invalid in (-1, 1, False, "0", None, 0.0):
                with (
                    self.subTest(field=field, invalid=invalid),
                    self.assertRaises(ValueError),
                ):
                    require_checks(self.receipt | {field: invalid}, self.inputs)
            with self.assertRaises(ValueError):
                require_checks(
                    {k: v for k, v in self.receipt.items() if k != field}, self.inputs
                )
        with self.assertRaises(ValueError):
            require_checks(self.receipt | {"opens": 1, "shorts": -1}, self.inputs)

    def test_status(self):
        for key, value in [
            ("domain", "hardware"),
            ("foundry_signoff", True),
            ("metal_checks", {}),
        ]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                require_checks(self.receipt | {key: value}, self.inputs)
        bad = copy.deepcopy(self.receipt)
        bad["metal_checks"]["19_space"] = 1
        with self.assertRaises(ValueError):
            require_checks(bad, self.inputs)

    def test_changed_artifact(self):
        for part in self.inputs:
            with self.subTest(part=part), self.assertRaises(ValueError):
                require_checks(self.receipt, self.inputs | {part: "changed"})
        with self.assertRaises(ValueError):
            strict('{"opens":1,"opens":0}')


class Timing(unittest.TestCase):
    def test_affine(self):
        # f = x + 3 y, tabulated on a nonuniform grid.
        x = (0.0, 1.0, 4.0)
        y = (1.0, 3.0)
        table = Table(x, y, tuple(a + 3 * b for a in x for b in y))
        self.assertEqual(table.value(2.5, 2), (8.5, 0))
        self.assertEqual(table.value(0, 3), (9, 0))
        self.assertEqual(table.value(8, 3), (13, 1))
        self.assertEqual(table.value(-1, -1), (3, 1))
        with self.assertRaises(ValueError):
            axis(x, float("nan"))
        with self.assertRaises(ValueError):
            Table(x, y, (1, 2))
        with self.assertRaises(ValueError):
            Table((0, 0), y, (1, 2, 3, 4))

    def test_rc(self):
        try:
            from parasitics import first_moments
        except ModuleNotFoundError as e:
            if e.name != "klayout":
                raise
            self.skipTest("install klayout for the physical extension")
        # Two 10-ohm series resistances with 1 and 2 pF taps.
        tree = first_moments([(0, 1, 10.0), (1, 2, 10.0)], {1: 1.0, 2: 2.0}, 0)
        self.assertAlmostEqual(tree[1], 30.0)
        self.assertAlmostEqual(tree[2], 50.0)
        mesh = first_moments([(0, 1, 20.0), (1, 0, 20.0)], {1: 3.0}, 0)
        self.assertAlmostEqual(mesh[1], 30.0)
        with self.assertRaises(ValueError):
            first_moments([(0, 1, 10.0), (2, 3, 10.0)], {3: 1.0}, 0)


class Integrity(unittest.TestCase):
    def test_population(self):
        t = checked_table(HERE / "results")
        computed = strict((HERE / "results/contrasts.json").read_text())
        self.assertEqual(computed["sensitivity"], clipping(t))
        self.assertEqual(computed["pilot"], selected(t))
        self.assertEqual(computed["versus_isolated_tt0"], cross(t))
        self.assertEqual(len(t), 672)
        self.assertEqual(computed["pilot"]["identical_mapped_pairs"], 0)
        self.assertEqual(
            computed["sensitivity"]["two_scripts"]["tt_3"]["zero_clipped"]["pairs"], 331
        )
        self.assertEqual(sum(int(r["setup_path_clips"] > 0) for r in t.values()), 71)
        self.assertAlmostEqual(sum(float(r["area_um2"]) <= 0 for r in t.values()), 0)

    def test_invalid_records(self):
        from report import summarize

        data = list(checked_table(HERE / "results").values())
        with self.assertRaises(ValueError):
            summarize(data[:-1])
        with self.assertRaises(ValueError):
            summarize(data + [data[0]])
        data[0]["required_ps"] = math.nan
        with self.assertRaises(ValueError):
            summarize(data)


if __name__ == "__main__":
    unittest.main()
