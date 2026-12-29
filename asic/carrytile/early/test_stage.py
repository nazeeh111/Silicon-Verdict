"""Check the stage choice, separation of concerns and matching controls."""

import tempfile
import unittest
from fractions import Fraction as Q
from pathlib import Path

from asic.carryspan import timing

from .. import proof as gates
from ..encoded import mapping as previous
from ..encoded.layout import stage as original
from . import forecast as f
from . import proof, stage


class Choice(unittest.TestCase):
    def test_selection(self):
        doc = f.locked()
        self.assertEqual(len(doc["training"]), 36)
        worst = list(map(Q, doc["minimum_by_advance_fs"]))
        self.assertEqual(doc["advance"], 4)
        self.assertLess(worst[3], 250000)
        self.assertEqual(worst[4], 275051)
        self.assertEqual(len(doc["predicted_fs"]), 24)
        self.assertEqual(doc["same_order_weight"], "1")
        self.assertFalse(doc["physical"] or doc["approved"])
        self.assertEqual(doc["decision"], "HOLD")

    def test_leave_width_out(self):
        train = f.evidence()
        for width, point in f.LEARN:
            x, y = f.estimates(train, point, width)
            changed = train.copy()
            for group in f.SPACES:
                key = (width, *group)
                changed[key] = (10**12, train[key][1])
            self.assertEqual(f.estimates(changed, point, width), (x, y))
        with self.assertRaisesRegex(ValueError, "missing training"):
            f.choose({})

    def test_sources_differ_only_at_pickoff(self):
        for name in f.ORDERS:
            left = stage.files(name + "-b112")
            right = stage.files(name + "-b108")
            parent = original.files(name + "-f8")
            for k in left:
                if k == "src/project.v":
                    fixed = (
                        right[k]
                        .replace(b"delayed_copy=tap[108]", b"delayed_copy=tap[112]")
                        .replace(
                            b"bypass_gate(.A(tap[108])", b"bypass_gate(.A(tap[112])"
                        )
                    )
                    self.assertEqual(left[k], fixed)
                    self.assertNotEqual(left[k], right[k])
                elif k not in ("info.yaml", "docs/info.md"):
                    self.assertEqual(left[k], right[k])
                    self.assertEqual(parent[k], right[k])
        with self.assertRaises(ValueError):
            stage.split("carrytile-b109")

    def test_guarded_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp).resolve() / "test"
            stage.stage("carrytile-b112", p)
            with self.assertRaises(ValueError):
                stage.stage("carrytile-b112", p)
            self.assertEqual(
                (p / "src/project.v").read_bytes(),
                stage.files("carrytile-b112")["src/project.v"],
            )

    def test_single_pin_intervention(self):
        from . import mapping

        for name in f.ORDERS:
            a, meta = mapping.recover(name + "-b112")
            b, changed = mapping.recover(name + "-b108")
            for field in ("area_um2", "cells", "recipe", "liberty", "yosys"):
                self.assertEqual(meta[field], changed[field])
            first, second = (gates.Network(n.decode("ascii")) for n in (a, b))
            self.assertEqual(first.cells.keys(), second.cells.keys())
            self.assertEqual(
                [k for k in first.cells if first.cells[k] != second.cells[k]],
                ["bypass_gate"],
            )
            kind, out, pins = first.cells["bypass_gate"]
            self.assertEqual(pins["A"], "tap[112]")
            self.assertEqual(
                second.cells["bypass_gate"], (kind, out, {**pins, "A": "tap[108]"})
            )
            self.assertEqual(first.registers, second.registers)
            with self.assertRaisesRegex(ValueError, "missing or extra branch"):
                proof.topology(second, 112)

    def test_original_fork(self):
        net, _ = previous.recover(previous.RECORDS, "carrytile", 8)
        graph = gates.Network(net.decode("ascii"))
        census = graph.structure()
        self.assertNotIn("direct_bypass_stage", census)
        for depth in (108, 112):
            with self.assertRaisesRegex(ValueError, "missing or extra branch"):
                proof.topology(graph, depth)
        with self.assertRaisesRegex(ValueError, "unregistered bypass"):
            proof.topology(graph, 109)
        with self.assertRaisesRegex(ValueError, "bypass depth"):
            timing.directed({}, census, "bypass", direct_bypass=112)


if __name__ == "__main__":
    unittest.main()
