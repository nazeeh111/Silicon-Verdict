"""Negative controls for the integration fixture and its technology comparison."""

import unittest
from pathlib import Path

from . import assemble as a
from . import inputs as i
from . import routes, simulation


class Experiment(unittest.TestCase):
    def test_geometry(self):
        ids = [
            a.slot(m, k) for m in range(24) if m not in (2, 5, 8, 10) for k in range(16)
        ]
        self.assertEqual(len({(x["x"], x["y"]) for x in ids}), 320)
        self.assertEqual(len({x["address"] for x in ids}), 320)
        for m, k in ((2, 0), (5, 7), (8, 15), (10, 12), (0, 16), (24, 0)):
            with self.assertRaises(ValueError):
                a.slot(m, k)

    def test_altered_input(self):
        doc = i.snapshot()
        self.assertEqual(len(doc["files"]), 56)
        with self.assertRaises(ValueError):
            i.verify_bytes(b"OTHER", doc["files"]["shuttle/config.yaml"])
        self.assertEqual(i.digest(a.REGISTRY.read_bytes()), simulation.REG)

    def test_renaming(self):
        body = b"module tt_um_silicon_verdict(); endmodule"
        self.assertEqual(
            a.project(body, "four", "routed"), b"module tt_um_sv27a(); endmodule"
        )
        self.assertNotEqual(
            a.project(body, "exchange4", "routed"), a.project(body, "four", "routed")
        )
        with self.assertRaises(ValueError):
            a.project(body + b" // tt_um_sv27a", "four", "routed")
        with self.assertRaises(ValueError):
            a.project(body + b"\nmodule extra(); endmodule", "four", "routed")

    def test_via_substitution(self):
        dummy = b"UNITS DISTANCE MICRONS 1000 ;\nDIEAREA ( 0 0 ) ( 202080 154980 ) ;\nROWCOL 1 5\n"
        dummy += b"\n".join(b"( 100 200 ) " + k.encode() for k in routes.ALLOWED)
        self.assertEqual(len(routes.positions(dummy)), 3)
        with self.assertRaises(ValueError):
            routes.positions(dummy + b"\n( 100 200 ) Via1_DC2L")
        with self.assertRaises(ValueError):
            routes.positions(dummy.replace(b"Via1_XY", b"Via1_YY"))

    def test_probe(self):
        data = simulation.probe()
        self.assertEqual(data.count(b"assign selects"), 32)
        self.assertEqual(data.count(b"assign power_up"), 32)
        self.assertEqual(data.count(b"check_mask."), 40)
        self.assertNotIn(b"force ", data)
        self.assertTrue(Path(a.REGISTRY).is_file())
