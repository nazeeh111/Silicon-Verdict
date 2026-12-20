"""Negative controls for the layout boundary and carrier-PDK report audit."""

import copy
import json
import unittest
from itertools import product

from . import audit, transfer
from . import clearance as c
from . import geometry as g


class Spacing(unittest.TestCase):
    def test_exact_cutoff_and_direction(self):
        right = {"fill": [], "wire": [(0, 2000, 1000, 3000)]}
        for gap in (210, 395, 400, 405, 415, 420, 425):
            left = {"wire": [], "fill": [(g.W - 1000 - gap, 2000, g.W - gap, 3000)]}
            summary = c.assess(left, right, (1, 0), (False, False))
            self.assertEqual(summary["count"], int(gap < 420))
            self.assertEqual(summary["extra_nm"], max(420 - gap, 0))
            if gap < 420:
                self.assertEqual(summary["closest"][0], gap**2)
                self.assertEqual(summary["closest"][1:3], ["fill", "wire"])
            for fx, fy in ((True, False), (False, True), (True, True)):
                self.assertEqual(c.assess(left, right, (1, 0), (fx, fy))["count"], 0)

    def test_diagonals(self):
        for x, y in product([0, 105, 210, 300, 415, 420], repeat=2):
            a = (g.W - x - 1000, g.H - y - 1000, g.W - x, g.H - y)
            b = (g.W, g.H, g.W + 1000, g.H + 1000)
            want = next(
                i for i in range(0, 421, 5) if (x + i) ** 2 + (y + i) ** 2 >= 420**2
            )
            self.assertEqual(c.minimum_move(a, b, (1, 1)), want)
        with self.assertRaisesRegex(ValueError, "invalid offset"):
            c.minimum_move(a, b, (0, 0))

    def test_all_reflections(self):
        left = {"fill": [(g.W - 1100, 2000, g.W - 100, 3000)], "wire": []}
        right = {"fill": [], "wire": [(g.W - 1120, 2000, g.W - 120, 3000)]}
        views = {k: {"fill": [], "wire": []} for k in g.CASES}
        views["carrytile"] = left
        views["carryrace"] = right
        study = c.enumerate_cases(views)
        self.assertEqual(study["orientations"], 1152)
        # The reflected self pair uses two copies of the synthetic fill.
        self.assertEqual(study["failures"], 3)
        self.assertEqual(study["largest_move_nm"], 220)
        expected = {
            ("carrytile", "carrytile"): (200, 220, ["fill", "fill"]),
            ("carrytile", "carryrace"): (220, 200, ["fill", "wire"]),
            ("carryrace", "carrytile"): (220, 200, ["wire", "fill"]),
        }
        for record in study["witnesses"]:
            gap, extra, kind = expected.pop((record["base"], record["neighbor"]))
            self.assertEqual(record["closest"][:3], [gap**2, *kind])
            self.assertEqual(record["extra_nm"], extra)
            self.assertEqual(record["reflection"], [True, False])
            self.assertEqual(record["offset"], [1, 0])
        self.assertFalse(expected)

    def test_real_map(self):
        result = c.outlines()
        self.assertEqual(result["all_outlines_minimum_nm2"], 3780**2)
        self.assertEqual(len(result["pairs"]), 28)
        self.assertEqual(result["minimum_nm2"], 3780**2)
        self.assertEqual(result["axis_gaps_nm"]["x"]["15360"], 18)
        self.assertEqual(result["axis_gaps_nm"]["y"]["3780"], 13)
        self.assertFalse(result["assigned"])


class Carrier(unittest.TestCase):
    def test_pinned_results(self):
        header, result = audit.separation()
        self.assertEqual(header["selected_nm"], 400)
        self.assertEqual(sum(t["meets"] for t in header["trials"]), 39)
        self.assertEqual(
            header["trials"][-1]["combined_nm2"] - g.search.TARGET, -33317865
        )
        for name in ("prior", "selected"):
            self.assertEqual(result[name]["orientations"], 1152)
            self.assertEqual(result[name]["violating_gaps"], 0)
        summary = json.loads(audit.OUT.read_bytes())
        self.assertEqual(
            summary["totals"],
            {
                "bare_markers": 28,
                "filler_markers": 0,
                "same_geometry": 19,
                "same_geometry_same_spice": 19,
                "controls_as_expected": 14,
            },
        )
        self.assertEqual(summary["decision"], "HOLD")

    def test_altered_runs(self):
        key = transfer.ALTERNATE
        first, _ = audit.archived(key)
        picked, _ = audit.separation()
        for route, value in [
            (("approved",), True),
            (("integrated",), True),
            (("selection",), None),
            (("checked_pdk",), first["source_pdk"]),
            (("streams", "filler"), first["streams"]["bare"]),
            (("networks", "bare", "text_sha256"), "0" * 64),
            (("networks", "bare", "capacitors"), 0),
            (("layouts", "filler", "devices", "width", "match"), True),
            (("layouts", "filler", "drc", "checks"), ["main"]),
            (("layouts", "bare", "drc", "markers"), 0),
        ]:
            altered = copy.deepcopy(first)
            node = altered
            for field in route[:-1]:
                node = node[field]
            node[route[-1]] = value
            with self.subTest(field=route), self.assertRaises(ValueError):
                audit.crosscheck(key, altered, picked)


if __name__ == "__main__":
    unittest.main()
