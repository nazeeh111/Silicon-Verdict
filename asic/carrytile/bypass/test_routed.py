"""Exercise the routing comparison with independent, earlier timing records."""

import gzip
import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from asic.carryspan import timing
from manufacturing.records import digest

from . import carrier, project, routed

EARLIER = project.HERE.parent / "records"


def prior(order):
    source = EARLIER / "timing" / "carrytile" / (order + "-tt.rpt.gz")
    return (
        json.loads((EARLIER / (order + ".json")).read_bytes()),
        json.loads(gzip.decompress(source.read_bytes())),
    )


def exercise(order, variant, data, doc):
    # The unmodified D bypass is broadcast. Deliberately feed that same
    # broadcast to all four selectors as a negative control.
    doc = dict(doc, mode=order + "-" + variant)
    views = {key: data["bypass"] for key in routed.VIEWS}
    with (
        patch.object(timing, "summarize", return_value=data),
        patch.object(timing, "directed", side_effect=lambda v, *_: v),
    ):
        return routed.results(doc, views)


class Routing(unittest.TestCase):
    def test_bound_projects(self):
        self.assertEqual(digest(project.LOCK.read_bytes()), routed.LOCK)
        self.assertEqual(routed.read_spec().PLAN, carrier.stage.PLAN)
        self.assertEqual(tuple(routed.selection()), project.MODES)
        for i, order in enumerate(routed.ORDERS):
            self.assertEqual(
                tuple(routed.selection(order)), project.MODES[2 * i : 2 * i + 2]
            )
        with self.assertRaisesRegex(ValueError, "unknown assignment"):
            routed.selection("carrybase")
        with self.assertRaisesRegex(ValueError, "different build"):
            routed.obtain({"carrytile-matched": carrier.PINS["carrytile-tagged"]})
        with self.assertRaisesRegex(ValueError, "crossed"):
            routed.load_layout("carrytile-tagged", carrier.PINS["carrytile-matched"])

    def test_only_selectors(self):
        for order in routed.ORDERS:
            registers = prior(order)[0]["registers"]
            for view, mask in routed.VIEWS:
                base = timing.program(registers, view).splitlines()
                changed = routed.program(registers, view, setting=mask).splitlines()
                diff = [(a, b) for a, b in zip(base, changed, strict=True) if a != b]
                pins = [
                    timing.names([registers["state"][102 + i]], "/Q")
                    for i in range(2)
                    if (mask >> i) & 1
                ]
                self.assertEqual(
                    diff,
                    [
                        ("set_case_analysis 0 " + n, "set_case_analysis 1 " + n)
                        for n in pins
                    ],
                )
            for view, setting in [("base", 1), ("arithmetic", 2), ("bypass", 4)]:
                with self.assertRaisesRegex(ValueError, "case analysis"):
                    routed.program(registers, view, setting=setting)

    def test_broadcast_control(self):
        for order, expected in zip(routed.ORDERS, (-672827, 206129), strict=True):
            doc, data = prior(order)
            for name, mismatches in (
                ("tagged", [0, 0, 0, 0]),
                ("matched", [0, 64, 64, 128]),
            ):
                row = exercise(order, name, data, doc)
                self.assertEqual(row["direct_minus_neural_fs"], expected)
                self.assertEqual(row["predicted_margin_fs"], abs(expected))
                self.assertTrue(row["strict_margin_over_50ps"])
                actual = [
                    len(v["contrary_end_directions"]) for v in row["bypass"].values()
                ]
                self.assertEqual(actual, mismatches)

    def test_strict_boundary(self):
        for order in routed.ORDERS:
            doc, data = prior(order)
            for margin in (-50001, 0, 49999, 50000, 50001):
                for channel in data["arithmetic"].values():
                    for j, v in enumerate(channel[:64]):
                        v["period_fs"] = 1000000 + (margin if j >= 32 else 0)
                row = exercise(order, "tagged", data, doc)
                self.assertEqual(row["predicted_margin_fs"], margin)
                self.assertEqual(row["strict_margin_over_50ps"], margin > 50000)

    def test_detect_changed_tap(self):
        order = routed.ORDERS[0]
        doc, data = prior(order)
        data["bypass"] = deepcopy(data["bypass"])
        data["bypass"]["rise"][-1]["period_fs"] += 1
        with self.assertRaisesRegex(ValueError, "timing tap"):
            exercise(order, "tagged", data, doc)


if __name__ == "__main__":
    unittest.main()
