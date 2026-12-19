"""Phase, roster, alias and simulation controls independent of hosted runs."""

import json
import unittest
from collections import Counter
from copy import deepcopy

from . import batch, blocks, issue, ticks


class Schedule(unittest.TestCase):
    def test_jobs(self):
        totals = Counter()
        for group in issue.read()["tasks"].values():
            stage = "prior" if group["population"] == "prior" else "new"
            for target in ("asic", "fpga"):
                for t, platform, side in batch.jobs(group, stage, target):
                    self.assertEqual(platform, target)
                    self.assertEqual(
                        t["method"], group["decisions"][t["method"]]["alias"]
                    )
                    if stage == "new" or platform == "fpga":
                        self.assertIsNone(side)
                    totals[stage, target, side] += 1
            with self.assertRaisesRegex(ValueError, "phase mismatch"):
                batch.jobs(group, "prior" if stage == "new" else "new", "asic")
        self.assertEqual(
            dict(totals),
            {
                ("prior", "fpga", None): 159,
                ("prior", "asic", "left"): 159,
                ("prior", "asic", "right"): 159,
                ("new", "fpga", None): 261,
                ("new", "asic", None): 261,
            },
        )

    def test_frozen(self):
        from . import seal

        self.assertEqual(batch.FORECAST, seal.LOCK)
        tasks = issue.read()["tasks"]
        _, plan = seal.read()
        count = 0
        for case, g in tasks.items():
            if g["population"] == "prior":
                with self.assertRaisesRegex(ValueError, "phase"):
                    batch.jobs(g, "evaluate", "asic")
                continue
            with self.assertRaisesRegex(ValueError, "reroll"):
                batch.jobs(g, "evaluate", "fpga")
            by_side = {"left": {}, "right": {}}
            for t, stage, side in batch.jobs(g, "evaluate", "asic"):
                self.assertEqual(stage, "asic")
                self.assertNotIn(t["method"], by_side[side])
                by_side[side][t["method"]] = t["sha256"]
                count += 1
            for x in by_side.values():
                self.assertEqual(x, plan["tasks"][case]["sources"])
        self.assertEqual(count, 522)

    def test_invalid(self):
        p = issue.read()
        for k, v in [
            ("alias", "ks"),
            (
                "task",
                {
                    "operation": "cin",
                    "graph": [0] * 16,
                    "method": "default",
                    "width": 16,
                    "sha256": "0" * 64,
                },
            ),
        ]:
            m = deepcopy(p)
            m["tasks"]["add-16"]["decisions"]["default"][k] = v
            with self.assertRaises(ValueError):
                issue.validate(m)
        self.assertEqual(len(issue.arms()), 12)
        self.assertEqual(
            Counter(t.split("-")[0] for t in issue.arms()),
            dict.fromkeys(blocks.OPERATIONS, 2),
        )

    def test_independent_ripple(self):
        # All eight full adders are constructed here, independently of Yosys and the generator.
        a, b = list(range(2, 10)), list(range(10, 18))
        cells = {}

        def cell(op, i, j):
            y = 18 + len(cells)
            cells[str(y)] = {
                "connections": {"A": [i], "B": [j], "Y": [y]},
                "type": "$_" + op + "_",
            }
            return y

        carry = "0"
        y = []
        for left, right in zip(a, b, strict=True):
            p = cell("XOR", left, right)
            y.append(cell("XOR", p, carry))
            carry = cell("OR", cell("AND", p, carry), cell("AND", left, right))
        ports = {
            k: {"bits": words, "direction": ("output" if k == "y" else "input")}
            for k, words in [("a", a), ("b", b), ("y", y)]
        }
        net = {"modules": {"top": {"cells": cells, "ports": ports}}}
        seen = ticks.simulate(json.dumps(net), 8, "add")
        self.assertEqual(seen["depth"], 16)
        self.assertEqual(seen["output_changes"][-1], 0)
        self.assertEqual(seen["transitions"], len(list(blocks.vectors(8, "add"))) - 1)
        cells["18"]["type"] = "$_AND_"
        with self.assertRaisesRegex(ValueError, "stable input"):
            ticks.simulate(json.dumps(net), 8, "add")
