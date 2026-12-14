"""Controls on the actual geometric witness and archived rejection."""

import json
import unittest
from copy import deepcopy

import adaptive_check
import net_check
import witness


class Witness(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads((witness.DATA / witness.FILE).read_bytes())
        self.route = self.doc["layout"]

    def test_exact(self):
        witness.verify(self.doc)
        coords = self.doc["paths"][witness.LOST]
        self.assertEqual(coords[0], [1, 96480, 31080])
        self.assertEqual(coords[-1], [1, 92160, 39900])

    def test_missing_contact(self):
        self.route["vias"] = [
            x for x in self.route["vias"] if x["center"] != [92160, 39900]
        ]
        with self.assertRaisesRegex(ValueError, "contact"):
            witness.paths(self.route)

    def test_wire_gap(self):
        segment = [2, 92160, 35700, 92160, 39900]
        self.route["wires"][self.route["wires"].index(segment)][-1] -= 50
        with self.assertRaisesRegex(ValueError, "geometric break"):
            witness.paths(self.route)

    def test_wrong_layer(self):
        self.route["vias"][0]["planes"][1] = "Via2"
        with self.assertRaisesRegex(ValueError, "invalid via"):
            witness.paths(self.route)

    def test_lost_orientation(self):
        pin = self.route["pins"][witness.LOST]
        x, y = pin["origin"]
        pin["rectangles"] = [[x + 1530, y + 1550, x + 2890, y + 1830]]
        with self.assertRaisesRegex(ValueError, "contact"):
            witness.paths(self.route)

    def test_hidden_sink(self):
        incomplete = deepcopy(self.doc)
        del incomplete["layout"]["pins"][witness.LOST]
        with self.assertRaisesRegex(ValueError, "incomplete signal"):
            witness.verify(incomplete)

    def test_wrong_resistance(self):
        self.doc["resistors"]["rows"][-1]["ohm"] = "10.123"
        with self.assertRaisesRegex(ValueError, "isolated resistance"):
            witness.verify(self.doc)

    def test_short_from_another_path(self):
        self.doc["resistors"]["rows"][0]["nodes"][-1] = witness.NET + ":50"
        with self.assertRaisesRegex(ValueError, "isolated resistance"):
            witness.verify(self.doc)

    def test_wrong_unit(self):
        self.doc["resistors"]["scale"] = "1 KOHM"
        with self.assertRaisesRegex(ValueError, "SPEF scale"):
            witness.verify(self.doc)

    def test_bad_report(self):
        self.doc["sta"]["ff"] = []
        with self.assertRaisesRegex(ValueError, "STA"):
            witness.verify(self.doc)

    def test_origins(self):
        first = json.loads((witness.DATA / "attempt-run.json").read_bytes())
        adaptive_check.files(first["manifest"], first["archive"], True)
        first["manifest"]["conclusion"] = "success"
        with self.assertRaises(ValueError):
            adaptive_check.files(first["manifest"], first["archive"], True)


class Names(unittest.TestCase):
    def test_pins(self):
        a = "\nEND SPECIALNETS\nNETS 1 ;\n    - n ( PIN k ) ( y B ) + USE SIGNAL ;\nEND NETS"
        b = "*5 n\n*2 y\n*D_NET *5 0.1\n*CONN\n*P k I\n*I *2:B O\n*CAP\n"
        self.assertEqual(net_check.def_nets(a), net_check.spef_nets(b))
        self.assertNotEqual(
            net_check.def_nets(a), net_check.spef_nets(b.replace(":B", ":A"))
        )
        with self.assertRaises(ValueError):
            net_check.def_nets(a.replace("y B", "PIN k"))


if __name__ == "__main__":
    unittest.main()
