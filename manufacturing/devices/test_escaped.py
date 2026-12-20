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

    def test_diode_pairs(self):
        bare = {"sg13_lv_nmos": 111, "sg13_lv_pmos": 111}
        protected = {**bare, "dantenna": 3, "dpantenna": 3}
        schematic.check_device_counts(bare, bare, 0)
        schematic.check_device_counts(protected, protected, 3)
        for expected in (
            bare,
            {**bare, "dantenna": 3},
            {**protected, "dpantenna": 1},
            {**protected, "other": 1},
            {**protected, "sg13_lv_nmos": True},
        ):
            with self.assertRaises(ValueError):
                schematic.check_device_counts(expected, expected, 3)
        with self.assertRaises(ValueError):
            schematic.check_device_counts(protected, bare, 3)
        with self.assertRaises(ValueError):
            schematic.check_device_counts(protected, protected, 2)

    def test_instance(self):
        self.assertEqual(sources.compare_logic(self.pnl, self.gates, self.cells), 2)
        table = schematic.netlist(self.pnl, self.cells)[0]
        self.assertEqual(set(table), {"bank0.g0", "bank5.g0"})
        self.assertEqual(table["bank5.g0"][1]["X"], "bank5.z0")

    def test_two_index_wires(self):
        def rename(b):
            return b.replace(b"\\bank0.z0 ", b"\\result[12][0] ").replace(
                b"\\bank5.z0 ", b"\\result[12][1] "
            )

        pnl, gates = map(rename, (self.pnl, self.gates))
        self.assertEqual(sources.compare_logic(pnl, gates, self.cells), 2)
        self.assertEqual(
            schematic.netlist(pnl, self.cells)[0]["bank0.g0"][1]["X"], "result[12][0]"
        )
        self.assertRaises(
            ValueError,
            sources.compare_logic,
            pnl,
            gates.replace(b"\\result[12][0]", b"\\result[12][1]"),
            self.cells,
        )
        for invalid in (
            b"result[12][0] ",
            b"\\result[12][0]",
            b"\\result[12][0][1] ",
            b"\\result[x][0] ",
        ):
            self.assertRaises(
                ValueError,
                schematic.netlist,
                pnl.replace(b"\\result[12][0] ", invalid),
                self.cells,
            )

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
