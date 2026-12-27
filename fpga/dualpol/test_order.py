"""Counterexamples for the two snapshots, conservative delay envelopes and timing gates."""

import copy
import unittest
from itertools import product
from unittest.mock import patch

from . import aperture, bounds, count, edges, hold, probes, reload, report, truth


class Sampling(unittest.TestCase):
    def test_hold_equality_is_insufficient(self):
        limits = {0: 0, 1: 1, 2: None}
        self.assertEqual(
            hold.fixed_point(limits, lambda _: limits),
            {"safe": 2, "rounds": [[1, 2]], "unresolved": [0]},
        )

    def test_eliminate_only_after_proving(self):
        def next_gaps(safe):
            return {0: 1, 1: 1 if 0 in safe else -3, 2: None if 1 in safe else 0, 3: -1}

        result = hold.fixed_point(range(4), next_gaps)
        self.assertEqual(result["rounds"], [[0], [1], [2]])
        self.assertEqual(result["unresolved"], [3])
        with self.assertRaisesRegex(ValueError, "nonmonotone"):
            hold.fixed_point([0, 1], lambda s: {0: -1 if s else 1, 1: -1})

    def test_control_contamination(self):
        inputs = {
            "D": [("intermediate", 12), ("direct", 27)],
            "intermediate": [("launch", 2)],
        }
        tests = [
            ({"launch": (8, 11), "direct": (0, 45)}, (22, 11)),
            ({"direct": (0, 45)}, (27, 45)),
            ({}, None),
        ]
        for leaves, answer in tests:
            self.assertEqual(
                hold.propagate(("intermediate", "D"), inputs, leaves).get("D"), answer
            )

    def test_signed_hold(self):
        sdf = """(DELAYFILE
 (CELL
  (INSTANCE test)
  (HOLD (posedge D) (posedge CLK) (-0.011:-0.010:-0.008))
  (HOLD (negedge D) (posedge CLK) (0.017:0.016:0.013))
 )
)"""
        self.assertEqual(hold.requirements(sdf, ["test"]), {"test": 35})
        with self.assertRaises(ValueError):
            hold.requirements(sdf.replace("negedge", "posedge"), ["test"])
        with self.assertRaises(ValueError):
            hold.requirements(sdf, ["test", "extra"])

    def test_no_overconfident_rounding(self):
        values = [(11, 92), (3, 17)]
        self.assertEqual(bounds.envelope(values, True), 5)
        self.assertEqual(bounds.envelope(values, False), 185)
        self.assertEqual(bounds.envelope([(0, 0)], True), 0)
        with self.assertRaises(ValueError):
            bounds.envelope([(-1, 0)], True)

    def test_every_fire_edge(self):
        payload = "c1ad" * 4
        line = f"7 15 {'00' * 22}{payload} a7"
        self.assertEqual(reload.decode(line, 7, "a7")[-1], (193, 173))
        for index in range(4):
            for error in ("c1ae", "c0ad"):
                tail = "c1ad" * index + error + "c1ad" * (3 - index)
                with self.assertRaisesRegex(ValueError, "all four launch"):
                    reload.decode(line.replace(payload, tail), 7, "a7")


class Limits(unittest.TestCase):
    def test_strict_reserve_and_equality(self):
        # Q0 can prove itself at a margin of five half ps. Until then
        # it can upset Q1. Once stable, only Q1's own margin of 8 remains.
        graph = {0: {0: 5}, 1: {0: 0, 1: 8}}
        result, verify = aperture.reserve(graph, {0: 5, 1: 3}, {1})
        self.assertEqual(
            result,
            {
                "critical": 5,
                "blocked_at_limit": [0, 1],
                "stages_below_limit": [[0], [1]],
            },
        )
        self.assertEqual(verify(0), ([], [[0], [1]]))
        self.assertEqual(verify(5), ([0, 1], []))

    def test_cannot_remove_a_switching_register(self):
        graph = {0: {0: 10}, 1: {0: 1, 1: 11}}
        static, _ = aperture.reserve(graph, {0: 3, 1: 3}, {1})
        dynamic, _ = aperture.reserve(graph, {0: 3, 1: 3}, {0, 1})
        self.assertEqual(static["critical"], 10)
        self.assertEqual(dynamic["critical"], 4)

    def test_twelve_corner_screens(self):
        info = report.deposited("hold")
        tests = [
            data[c]["screens"]
            for data in info["layouts"].values()
            for c in ("ff", "tt", "ss")
        ]
        self.assertEqual(len(tests), 12)
        self.assertTrue(
            all(
                a["inductive"]["safe"] == 142 and b["conventional"] == 142
                for a, b in tests
            )
        )
        self.assertEqual(sum(b["inductive"]["safe"] == 142 for _, b in tests), 8)
        self.assertEqual(min(b["all_register_margin"] for _, b in tests), 129)


class Paths(unittest.TestCase):
    def test_stability_overapproximates_every_assignment(self):
        for left, right in product((0, 1, truth.X), repeat=2):
            for sign, fn in [("&", int.__and__), ("|", int.__or__), ("^", int.__xor__)]:
                values = {
                    fn(a, b)
                    for a, b in product((0, 1), repeat=2)
                    if left in (a, truth.X) and right in (b, truth.X)
                }
                expected = truth.X if len(values) > 1 else values.pop()
                self.assertEqual(truth.Logic.gate(sign, left, right), expected)

    def test_distinguish_the_two_criteria(self):
        path = {"path": [("q", 0), ("x", 1)], "side": ["s"]}
        a = {"q": 0, "x": 1, "s": 0}
        b = {"q": 1, "x": 0, "s": 1}
        flip = count.trace(path, a, b)
        self.assertTrue(flip["all_edges"])
        self.assertFalse(flip["strict"])
        self.assertTrue(count.trace(path, {**a, "s": 1}, b)["strict"])
        self.assertFalse(count.trace(path, a, {**b, "x": 1})["all_edges"])

    def test_cannot_erase_a_real_moving_input(self):
        mode = "carrytile-matched"
        good = edges.record(mode)
        expected = {k: v for k, v in good.items() if k not in ("banks", "samples")}
        bad = copy.deepcopy(good)
        removed = set()
        for path in bad["paths"]:
            if path["branch"] == "bypass":
                for name in ("_1579_/A1", "_1819_/A1"):
                    if name in path["side"]:
                        path["side"].remove(name)
                        removed.add(name)
        self.assertEqual(len(removed), 2)
        # Even if someone supplied the modified in-memory capture after
        # the archive seal, a fresh physical path comparison must reject it.
        fixture = (expected, None, None, None, good["banks"])
        with (
            patch.object(probes, "prepare", return_value=fixture),
            self.assertRaisesRegex(ValueError, "side pin"),
        ):
            probes.reconstruct(mode, bad)
