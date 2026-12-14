"""Faults in a tiny hand-built UP5K netlist and in a synchronous path."""

import copy
import unittest

import primitives as p


def adder():
    ports = {
        "clk": {"bits": [1], "direction": "input"},
        "a": {"bits": list(range(2, 10)), "direction": "input"},
        "b": {"bits": list(range(10, 18)), "direction": "input"},
        "y": {"bits": list(range(18, 26)), "direction": "output"},
    }
    cells = {}

    def cell(name, kind, wires, **params):
        cells[name] = {
            "type": kind,
            "connections": {key: [v] for key, v in wires.items()},
            "parameters": params,
        }

    for i in range(16):
        cell("in" + str(i), "SB_DFF", {"D": 2 + i, "C": 1, "Q": 26 + i})
    c = "0"
    for i in range(8):
        a, b = 26 + i, 34 + i
        cell(
            "sum" + str(i),
            "SB_LUT4",
            {"I0": a, "I1": b, "I2": c, "I3": "0", "O": 42 + i},
            LUT_INIT="1001011010010110",
        )
        cell("out" + str(i), "SB_DFF", {"Q": 18 + i, "C": 1, "D": 42 + i})
        if i != 7:
            cell(
                "carry" + str(i), "SB_CARRY", {"I0": a, "I1": b, "CI": c, "CO": 50 + i}
            )
            c = 50 + i
    return {"ports": ports, "cells": cells}


class Gates(unittest.TestCase):
    def test_column_order(self):
        for v in (0, 1, 2, 3, 127, 256, 512, 255, 32767, 65535):
            self.assertEqual(
                sum(((q >> v) & 1) << i for i, q in enumerate(p.INPUTS)), v
            )
        for bit in range(4):
            table = "".join(str((i >> bit) & 1) for i in reversed(range(16)))
            self.assertEqual(p.lut4(table, p.INPUTS[:4]), p.INPUTS[bit])

    def test_arithmetic(self):
        top = adder()
        report = p.prove(top, 1, 1)
        self.assertEqual(report["all_inputs"], 65536)
        self.assertEqual(report["counts"]["SB_CARRY"], 7)
        top["cells"]["sum0"]["parameters"]["LUT_INIT"] = "1001011010010111"
        with self.assertRaisesRegex(
            ValueError, "wrong LUT network on bit 0 for inputs 0, 0"
        ):
            p.prove(top, 1, 1)

    def test_structure(self):
        design = adder()
        for name, pin, change in [
            ("in0", "C", 2),
            ("out7", "Q", 18),
            ("sum1", "I2", 43),
            ("sum2", "I1", 19),
            ("carry0", "CI", "x"),
            ("out2", "D", 1),
        ]:
            net = copy.deepcopy(design)
            net["cells"][name]["connections"][pin] = [change]
            with self.assertRaises(ValueError):
                p.prove(net, 1, 1)

    def test_wrong_timing(self):
        clk = "posedge clk"
        edges = [
            {"type": name, "delay": delay}
            for name, delay in (
                ("clk-to-q", 1.5),
                ("routing", 5),
                ("logic", 3),
                ("setup", 0.5),
            )
        ]
        report = {
            "fmax": {"clk": {"achieved": 100, "constraint": 12}},
            "critical_paths": [
                {"from": clk, "to": clk, "path": edges},
                {"from": "<async>", "to": clk, "path": []},
            ],
        }
        self.assertEqual(p.routed(report)["ps"], 10000)
        edges[1]["delay"] = 5.001
        with self.assertRaisesRegex(ValueError, "path sum"):
            p.routed(report)


if __name__ == "__main__":
    unittest.main()
