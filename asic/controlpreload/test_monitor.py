"""Counterexamples for conditional launch masks, paired sweeps and serial replay."""

import json
import unittest
from copy import deepcopy
from itertools import combinations
from random import Random

from asic.accumulator.paths import Network
from bench.fourpair import certificate, suites
from bench.fourway import wires
from firmware import fourway

from . import bus, fpga, graph, search, verify


class Monitor(unittest.TestCase):
    def test_masks(self):
        table = graph.source("exchange4")
        for first in range(256):
            for private in graph.POLICIES:
                frames = graph.state("exchange4", private, 255 - first, first)
                bits = graph.change(*frames[:2]).intersection(graph.CONTROL)
                launches = verify.launched(255 - first, first, private == "private")
                self.assertEqual(sum(1 << n for n in bits), launches)
                kept, _ = graph.project(table, frames)
                self.assertTrue(121 in kept and 122 not in kept)
                if private == "private":
                    self.assertEqual(kept.intersection(range(24, 32)), {24, 31})
                    self.assertEqual([s[3] for s in frames], [1, 0, 128, 192])

    def test_self_feedback_is_included(self):
        table = graph.source("four")
        state = graph.state("four", "private", 61, 0)
        keep, leaders = graph.project(table, state)
        self.assertEqual((state[1][3] & 1, state[2][3] & 1), (0, 0))
        self.assertIn(24, keep)
        self.assertEqual(leaders["ff"], (1173925, 24))
        del table["control_sources"]["31"]
        with self.assertRaisesRegex(ValueError, "unexplained"):
            graph.project(table, state)

    def test_cross_bank_and_missing_timing(self):
        cells, versions, _ = wires.roots("four", False)
        model = cells["sg13cmos5l_stdcell.v"].decode()
        for address, source, reason in (
            (48, 24, "cross-lane"),
            (0, 0, "uncovered held"),
        ):
            net = Network(versions["routed"])
            lookup = {x[0]: k for k, x in net.registers.items()}
            net.pins[lookup[address]]["D"] = net.pins[lookup[source]]["Q"]
            with self.assertRaisesRegex(ValueError, reason):
                graph.cones(net, model)
        with self.assertRaisesRegex(ValueError, "unknown policy"):
            graph.packet("four", "unregistered", 61, 0)

    def test_reference_need_not_be_constant(self):
        # Including the second item breaks the control criterion. Removing it
        # leaves a feasible singleton. Testing just the full menu would fail.
        rows = [(40, 50, 1, 60000), (1, 80, 59000, 60001)]
        order = [(0, 1, "o")]
        ref = [(2, 3, "r")]
        self.assertIsNone(suites.best(rows, order, ref))
        self.assertEqual(search.optimum(rows, order, ref), 10)

    def test_every_small_subset(self):
        rng = Random(1301)
        for _ in range(180):
            n = rng.randrange(1, 9)
            grid = [
                [rng.randrange(10) for j in range(4)]
                + [rng.randrange(8) * 10000, rng.randrange(14) * 10000]
                for i in range(n)
            ]
            order = [(0, 1, "a"), (2, 3, "b")]
            ref = [(4, 5, "g")]
            eligible = {}
            for width in range(1, n + 1):
                for mask in combinations(range(n), width):
                    a, b, c, d, clock, guard = (
                        max(grid[k][j] for k in mask) for j in range(6)
                    )
                    if guard - clock > 50000:
                        eligible[sum(1 << i for i in mask)] = min(b - a, d - c)
            self.assertEqual(
                search.optimum(grid, order, ref), max(eligible.values(), default=None)
            )
            for threshold in (-2, 1, 4):
                answers = [m for m, v in eligible.items() if v >= threshold]
                points = [
                    {i: z for i, z in enumerate(entry)}
                    | {("m", "v", "clock"): entry[4], ("m", "v", 6): entry[5]}
                    for entry in grid
                ]
                conditions = verify.controls(
                    points, [("m", "v", 6)]
                ) + certificate.encoding(points, [(0, 1), (2, 3)], {}, threshold, False)
                cover = certificate.close(conditions, n)
                selected = 0
                for mask in answers:
                    selected |= mask
                self.assertEqual(cover, selected)
                if selected:
                    witness = certificate.minimum(conditions, cover, n)
                    self.assertIn(witness, answers)
                    self.assertEqual(
                        witness.bit_count(), min(mask.bit_count() for mask in answers)
                    )

    def test_private_fault_and_mask(self):
        prog = bus.Program("four", "private", 61, 0)
        prog.begin()
        prog.slow(False, 0, 0)
        prog.slow(True, 31, 0)
        with self.assertRaisesRegex(ValueError, "preparation"):
            prog.slow(True, 48, 61)
        tag = "w00061-3"
        for mode in graph.MODES:
            a = graph.state(mode, "private", 61, 0)
            b = graph.state(mode, "broadcast", 61, 0)
            self.assertEqual(a[2][6:14], b[2][6:14])
            self.assertNotEqual(a[2][3], b[2][3])
            probe = bus.catalog.read()["vectors"][tag]
            tx = fpga.requests(mode, 61, 0)
            self.assertEqual(fourway.decode(mode, tx[1]), (61, 0, 2, 15, 3, 1))
            _, replies, _ = fpga.stages(mode, tx)
            self.assertEqual(fpga.check_trace(mode, probe, replies), [b[2][3], a[2][3]])
            damaged = deepcopy(replies)
            corrupt = bytearray.fromhex(damaged[-1][1])
            corrupt[12 + 3] ^= 1
            damaged[-1][1] = fourway.protect(corrupt[:-1]).hex()
            with self.assertRaisesRegex(ValueError, "control"):
                fpga.check_trace(mode, probe, damaged)
            with self.assertRaisesRegex(ValueError, "serial"):
                fpga.check_trace(mode, probe, replies[:10] + replies[12:])

    def test_minimum_witnesses(self):
        data = json.loads((search.OUT / "proof.json").read_bytes())
        self.assertIs(data["physical"], False)
        for question in ("leaders", "order"):
            cases = data["results"]
            self.assertFalse(cases["broadcast/" + question]["control_only_feasible"])
            private = cases["private/" + question]["levels"]
            self.assertEqual(
                len(private["robust"]["minimum"]), 4 if question == "leaders" else 5
            )
            self.assertGreater(private["robust"]["control_margin_fs"], 50000)
            self.assertGreater(private["robust"]["lead_fs"], 50000)
            self.assertEqual(private["tighter"]["viable"], 0)
