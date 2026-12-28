"""Mutation tests against the archived routed inputs. No simulator required."""

import unittest

from ... import proof
from .. import design, directional, project
from . import audit, counterexample


class Binding(unittest.TestCase):
    def test_archived_graphs(self):
        rows = audit.report()
        self.assertEqual(
            audit.formatted(rows), (audit.HERE / "binding.json").read_bytes()
        )
        fingerprints = set()
        for layout in rows["layouts"].values():
            pins = []
            for lane in layout["lanes"]:
                pins.extend(lane["d_pins"])
                self.assertEqual(lane["multi_column_cells_excluding_bit_zero"], 0)
                fingerprints.add(lane["arithmetic_sha256"])
            self.assertEqual(len(set(pins)), 64)
        self.assertEqual(len(fingerprints), 8)

    def test_only_module_labels_changed(self):
        for mode in directional.LAYOUTS:
            base, variant = project.split(mode)
            original = design.rtl(base, variant)
            changed = counterexample.mutate(original)
            self.assertEqual(original, counterexample.mutate(changed))
            lines = [
                (a, b)
                for a, b in zip(
                    original.splitlines(), changed.splitlines(), strict=True
                )
                if a != b
            ]
            self.assertEqual(len(lines), 2)
            for lane, (a, b) in enumerate(lines):
                self.assertEqual(a.split()[1:], b.split()[1:])
                method = a.split()[0].removeprefix("sv_")
                with self.assertRaisesRegex(ValueError, "arithmetic module"):
                    audit.source_lane(changed, lane, method, variant)

    def test_enable_and_endpoint_mutations(self):
        _, raw, _, _ = directional.package("carrytile-matched")
        net = proof.Network(raw.decode())
        with self.assertRaisesRegex(ValueError, "D pin ancestry"):
            audit.trace_lane(net, 0, 1, "matched")
        cells = net.cells
        cells[net.bybit[0]][2]["D"] = cells[net.bybit[1]][2]["D"]
        with self.assertRaisesRegex(ValueError, "D pin ancestry"):
            audit.trace_lane(net, 0, 0, "matched")

    def test_arithmetic_hash_excludes_control_merges(self):
        nodes = [
            ["xor", "X", {"A": "a[0]", "B": "q[0]"}],
            ["and", "X", {"A": 0, "B": None}],
            ["inv", "Y", {"A": 1}],
        ]
        original = audit.arithmetic(nodes)
        self.assertEqual(original["arithmetic_cells"], 1)
        nodes[1][0] = "nand"
        self.assertEqual(audit.arithmetic(nodes), original)
        nodes[0][0] = "xnor"
        self.assertNotEqual(audit.arithmetic(nodes), original)
