"""Independent shape and control checks for the selected diagnostic."""

import json
import unittest
from copy import deepcopy

from . import check
from . import propose as p


def read(path):
    return json.loads(path.read_bytes())


class Control(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hist = (
            p.HERE.parents[2]
            / "characterization"
            / "shuttle27"
            / "records"
            / "four"
            / "comparison.json"
        )
        cls.prior = {k: v["drc"] for k, v in read(hist)["layouts"].items()}
        cls.report = read(check.ROOT / "checks.json")
        cls.gds = read(check.ROOT / "summary.json")["streams"]["filler"]

    def check_acceptance(self, r, gds):
        check.confirm(r, {"drc": self.prior}, gds)

    def test_baselines(self):
        self.assertEqual(self.prior["bare"]["markers"], 4)
        self.assertEqual(self.prior["filler"]["markers"], 0)
        self.assertNotEqual(
            self.prior["bare"]["category_names_sha256"],
            self.prior["filler"]["category_names_sha256"],
        )
        self.check_acceptance(self.report, self.gds)
        for old in self.prior.values():
            with self.assertRaisesRegex(ValueError, "missing rules"):
                self.check_acceptance(self.report, old["gds"])

    def test_omissions_and_false_green(self):
        for k, v in (
            ("markers", 1),
            ("markers_present", True),
            ("category_instances", 574),
            ("marker_sha256", "f" * 64),
            ("runner", "a" * 64),
            ("checks", ["main", "antenna"]),
            ("violations", {"M2": {"top": 1}}),
        ):
            with self.subTest(k=k):
                changed = deepcopy(self.report)
                changed["rules"][k] = v
                with self.assertRaisesRegex(ValueError, "missing rules"):
                    self.check_acceptance(changed, self.gds)
        for k in ("reference", "flipflop", "width"):
            with self.subTest(k=k):
                changed = deepcopy(self.report)
                changed["devices"][k]["match"] = k != "reference"
                with self.assertRaisesRegex(ValueError, "LVS coverage"):
                    self.check_acceptance(changed, self.gds)

    def test_all_edges(self):
        summary = read(check.ROOT / "summary.json")
        rows = summary["selection"]
        self.assertEqual([r["edge_nm"] for r in rows], list(range(210, 421, 5)))
        target = p.W * p.H * 35
        self.assertEqual(target, 100 * summary["target_area_nm2"])
        for r in rows:
            self.assertIs(r["meets"], 100 * r["combined_nm2"] >= target)
            self.assertGreaterEqual(r["combined_nm2"], r["clipped_nm2"])
        passing = [r for r in rows if r["meets"]]
        self.assertEqual(len(passing), 16)
        self.assertEqual(passing[-1]["edge_nm"], summary["edge_nm"])
        self.assertEqual(
            passing[-1]["set_sha256"],
            summary["geometry"]["layers"]["M2"]["rectangles_sha256"],
        )
        self.assertEqual(summary["edge_nm"], 285)
        self.assertEqual(rows[15]["combined_nm2"] - target // 100, 2167410)
        self.assertEqual(rows[16]["combined_nm2"] - target // 100, -463590)

    def test_clipping_exact_minimum_and_round_trip(self):
        edge = 285
        boxes = [
            (0, 0, 1285, 1285),
            (5000, 5000, 5995, 6500),
            (p.W - 1285, p.H - 1285, p.W, p.H),
        ]
        got = p.clip(boxes, edge)
        self.assertEqual(
            got,
            [
                (edge, edge, 1285, 1285),
                (p.W - 1285, p.H - 1285, p.W - edge, p.H - edge),
            ],
        )
        self.assertEqual(got, p.clip(got, edge))


if __name__ == "__main__":
    unittest.main()
