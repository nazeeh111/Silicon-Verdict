"""Checks on published constraints, both UART panels and malformed requests."""

import unittest
from pathlib import Path

import port


class Board(unittest.TestCase):
    def test_pins(self):
        text = (port.HERE / "board.xdc").read_text()
        port.xdc(text)
        for changed in (
            text.replace("AU36", "AU33"),
            text.replace("5.000", "4.000"),
            text.replace("DIFF_SSTL15", "LVDS_25"),
            text.replace("AV40", "AV39"),
            text.replace("AM39", "AN39"),
            text + "set_false_path -from [all_inputs]\n",
        ):
            with self.assertRaises(ValueError):
                port.xdc(changed)

    def test_vectors(self):
        totals = []
        for panel in port.PANELS:
            txn = port.metadata(panel)
            self.assertFalse(txn["device_tested"] or txn["placed"] or txn["bitstream"])
            totals.append(txn["accepted"])
            data = port.bench(panel)
            self.assertEqual(data.count("if(red_n!==0)"), 6)
            self.assertIn("if (tx!==1 || fault!==0 || accepted!==0)", data)
            self.assertNotIn("sv_icebreaker dut", data)
        self.assertEqual(sum(totals), 82)

    def test_simulated_replies(self):
        for panel in port.PANELS:
            reference = [
                [r["request_hex"], r["reply_hex"]] for r in port.snapshot.frames(panel)
            ]
            path = port.HERE / "simulation" / (panel + ".json")
            self.assertEqual(path.read_bytes(), port.formatted(reference))

    def test_report_flow(self):
        script = Path(port.HERE / "implement.tcl").read_text()
        self.assertIn(port.BOARD, script)
        for name in (
            "report_cdc",
            "report_route_status",
            "report_timing_summary",
            "report_drc",
        ):
            self.assertIn(name, script)
        for name in (
            "write_bitstream",
            "program_hw_devices",
            "open_hw_manager",
            "connect_hw_server",
        ):
            self.assertNotIn(name, script)


if __name__ == "__main__":
    unittest.main()
