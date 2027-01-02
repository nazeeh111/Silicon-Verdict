"""Check the evidence path and independent geometry and charge controls."""

import unittest
from copy import deepcopy

from .decision import evaluate
from .electrical import RUNS, netlist
from .geometry import decode, layout_library, layouts, match
from .inputs import inputs
from .projection import example
from .results import box, contrast, costs, dump, read, request, summarize, trial, valid
from .spice import at, integral, verify_meter


class MeasureTests(unittest.TestCase):
    def test_clipped_trapezoids(self):
        x = [1, 3, 4, 11]
        y = [-3, 3, 6, 27]
        for a, b in ((1, 11), (2, 8), (2.1, 2.9), (3, 4), (3, 7.9), (3.99, 4.01)):
            self.assertAlmostEqual(
                integral(x, y, a, b), 1.5 * (b * b - a * a) - 6 * (b - a)
            )
        self.assertEqual(at(x, y, 2), 0.0)
        with self.assertRaises(ValueError):
            integral(x, y, -1, 3)
        verify_meter("q_aa = -1.5e-14\n", "aa", 27, 1.8)
        with self.assertRaises(ValueError):
            verify_meter("q_aa = -1.5e-14\n", "aa", 28, 1.8)
        with self.assertRaises(ValueError):
            verify_meter("q_aa = -1.5e-14\nq_aa = -1.5e-14", "aa", 27, 1.8)

    def test_deck_inventory(self):
        self.assertEqual(len(set(RUNS)), 19)
        a, signals, meters = netlist(1180, 1000, "resolved", "* library omitted")
        self.assertEqual(len(signals), len(set(signals)))
        self.assertEqual(len(meters), 4)
        self.assertEqual(a.count(" 60\n"), 12)
        self.assertEqual(a.count(" 0 1.5f"), 24)
        self.assertEqual(a.count(" 0 8f"), 4)
        self.assertEqual(a.count(" sky130_fd_sc_hd__and2_1"), 8)
        self.assertEqual(a.count(" sky130_fd_sc_hd__or2_1"), 8)

    def test_negative_controls(self):
        entry = read("carry")["fine-1000-1180"]
        for field, val in (
            ("points", 10),
            ("method", "tight"),
            ("A_ps", True),
            ("B_ps", 1000),
            ("deck_sha256", ""),
            ("data_sha256", None),
        ):
            with self.assertRaises(ValueError):
                valid(entry | {field: val}, ("fine", 1000, 1180))
        for field, val in (
            ("native_aJ", 0),
            ("cells_aJ", [0] * 4),
            ("energy_aJ", True),
            ("forward_aJ", float("nan")),
            ("excursion_ppm", [0] * 3),
        ):
            e = deepcopy(entry)
            e["readings"]["pos0"][field] = val
            with self.assertRaises(ValueError):
                valid(e, ("fine", 1000, 1180))

    def test_science(self):
        records = read("carry")
        findings = summarize(records, "carry")
        self.assertEqual(
            [findings[str(x)]["eligible"] for x in (720, 360, 180, 90, 45, 15)],
            [[], [], ["left"], ["left"], ["left", "right"], ["left", "right"]],
        )
        self.assertEqual([y["choice"] for y in findings["180"]["rows"]], ["sop", "sop"])
        left, right = trial(records, "fine", "110", 180)
        for x in [left, right]:
            self.assertEqual(
                [v > 500000 for v in x["excursion_ppm"]], [False, True, False, False]
            )
        self.assertGreater(right["cells_aJ"][-1] - left["cells_aJ"][-1], 8000)
        for gap in (720, 360):
            money = box(records, gap)
            req = request(money)
            self.assertEqual(evaluate(dump(req))["counter"]["max_count_error"], 1)
            for p in (0, 1):
                observed = contrast(costs(records, "fine", gap), p)
                self.assertGreater(observed * (-1) ** p, 6)
                events = [k for k in money if k.count("1") % 2 == 0]
                req["reading"] = {"events": events, "count": 4 * (1 - p), "error": 1}
                self.assertEqual(
                    evaluate(dump(req))["eligible"], [("right", "left")[p]]
                )

    def test_public_projection(self):
        ex = example()
        self.assertEqual(sum(x["eligible"] for x in ex["columns"].values()), 103)
        self.assertTrue(
            all(x["eligible"] <= x["opposite"] for x in ex["columns"].values())
        )


class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gds = layouts()
        cls.files = inputs()

    def test_geometry(self):
        total = 0
        for name, data in self.gds.items():
            schema = self.files[f"sky130_fd_sc_hd__{name}.spice"]
            result = match(data, schema)
            total += len(result)
            for a, b, c, d in result:
                self.assertGreater(min(a, b, c, d), 0)
            self.assertEqual(
                len(result), sum(r.startswith("X") for r in schema.splitlines())
            )
        self.assertEqual(total, 76)
        full = layout_library(self.files, self.gds)
        self.assertEqual(full.count(" ad="), 76)
        self.assertEqual(full.count(" ps="), 76)

    def test_mismatch(self):
        data = self.gds["and2_1"]
        c = self.files["sky130_fd_sc_hd__and2_1.spice"]
        for bad in (
            c.replace("420000u", "430000u", 1),
            c.replace(" VNB ", " VPB "),
            c.replace(" A ", " B "),
            c.replace(" VNB sky130", " VPB sky130", 1),
        ):
            self.assertNotEqual(c, bad)
            with self.assertRaises(ValueError):
                match(data, bad)
        with self.assertRaises(ValueError):
            decode(data[:10])
