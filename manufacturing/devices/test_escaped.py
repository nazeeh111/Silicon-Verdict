"""Retain complete flattened names when comparing powered and delivery graphs."""

import unittest

from . import schematic, sources


class Escaped(unittest.TestCase):
    def setUp(self):
        self.cells = {"sg13cmos5l_and2_1": (("A", "B", "X", "VDD", "VSS"), {}, "")}
        prefix = """module tt_um_silicon_verdict (clk,ena,rst_n,VPWR,VGND,ui_in,uio_in,uio_oe,uio_out,uo_out);
 input clk; input ena; input rst_n; inout VPWR; inout VGND;
 input [7:0] ui_in; input [7:0] uio_in; output [7:0] uio_oe;
 output [7:0] uio_out; output [7:0] uo_out;
 wire net303; wire net287;
"""
        prefix += "".join(f" wire net{j};\n" for j in range(16))
        suffix = "".join(
            f" assign uio_{'out' if j >= 8 else 'oe'}[{j % 8}] = net{j};\n"
            for j in range(16)
        )

        def net(power):
            cells = ""
            for i in (0, 5):
                cells += f" wire \\bank{i}.z0 ;\n"
                cells += f" sg13cmos5l_and2_1 \\bank{i}.g0  (.A(net303), .B(net287), .X(\\bank{i}.z0 ){power});\n"
            return (prefix + cells + suffix + "endmodule").encode()

        self.pnl = net(", .VDD(VPWR), .VSS(VGND)")
        self.gates = net("")

    def test_instance(self):
        self.assertEqual(sources.compare_logic(self.pnl, self.gates, self.cells), 2)
        table = schematic.netlist(self.pnl, self.cells)[0]
        self.assertEqual(set(table), {"bank0.g0", "bank5.g0"})
        self.assertEqual(table["bank5.g0"][1]["X"], "bank5.z0")

    def test_partial_names(self):
        for r in (
            b"bank0.g0  ",
            b"\\bank0.g0",
            b"\\bank5.g0 ",
            b"\\bank0..g0 ",
            b"\\bank0/g0 ",
        ):
            for i in (0, 1):
                pair = [self.pnl, self.gates]
                pair[i] = pair[i].replace(b"\\bank0.g0  ", r)
                self.assertRaises(ValueError, sources.compare_logic, *pair, self.cells)

    def test_wiring(self):
        for before, after in (
            (b"A(net303)", b"A(net287)"),
            (b"X(\\bank5.z0 ", b"X(\\bank0.z0 "),
        ):
            self.assertRaisesRegex(
                ValueError,
                "delivery gate differs",
                sources.compare_logic,
                self.pnl,
                self.gates.replace(before, after),
                self.cells,
            )
