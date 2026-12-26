"""Treat power as separate only after proving exact logical isolation."""

import hashlib
import unittest
from copy import deepcopy

from . import place as P
from .test_frame import pipeline

NET = """module wrapper(clk, rstn, x, y, VDD, VSS);
 inout VDD;
 inout VSS;
endmodule
"""


def example():
    original = pipeline()
    ports = {
        k: {"direction": "output" if k == "y" else "input", "bits": v}
        for k, v in original["ports"].items()
    }
    for j, k in enumerate(P.RAILS):
        ports[k] = {"direction": "inout", "bits": [300 + j]}
    cells = {
        str(i): {
            "type": code,
            "connections": {
                label: [n] for label, n in zip(P.domain.WIRE[code], pins, strict=True)
            },
        }
        for i, (code, *pins) in enumerate(original["cells"])
    }
    return {"ports": ports, "cells": cells}


class Power(unittest.TestCase):
    def test_text_and_file_digest(self):
        source = P.F.HERE / "plan.md"
        self.assertEqual(P.sha(source), P.F.PLAN)
        self.assertEqual(P.sha(source), P.sha(source.read_bytes()))
        self.assertEqual(P.sha(b"\x00\xff"), hashlib.sha256(b"\x00\xff").hexdigest())
        self.assertNotEqual(P.sha(b"sample"), P.sha(b"sample\n"))

    def test_preserve_every_wire(self):
        src = example()
        saved = deepcopy(src)
        view, note = P.project(NET, src)
        self.assertEqual(src, saved)
        self.assertEqual(P.domain.unroll(view, True), P.domain.unroll(pipeline(), True))
        self.assertEqual(note["rails"], {k: saved["ports"][k] for k in P.RAILS})
        files = {
            "left/" + P.NAME: P.canonical(note),
            "left/routed.v": NET,
            "left/circuit.json": P.canonical(
                {"network": view, "subject": P.lock.digest(NET)}
            ),
        }
        self.assertEqual(P.verify_side(files, "left"), note)
        note["rails"]["VSS"]["bits"] = [80]
        files["left/" + P.NAME] = P.canonical(note)
        with self.assertRaisesRegex(ValueError, "participates"):
            P.verify_side(files, "left")

    def test_reject_used_rail(self):
        for pin in ("Q", "D", "C"):
            src = example()
            src["cells"]["0"]["connections"][pin] = [300]
            with self.assertRaisesRegex(ValueError, "participates"):
                P.project(NET, src)
        for pin in ("A", "B", "Y"):
            src = example()
            src["cells"]["24"]["connections"][pin] = [301]
            with self.assertRaisesRegex(ValueError, "participates"):
                P.project(NET, src)
        with self.assertRaisesRegex(ValueError, "reference"):
            P.project(
                NET.replace("endmodule", "assign y[0] = VSS;\nendmodule"), example()
            )

    def test_reject_bad_interface(self):
        for key, data in (
            ("other", {"bits": [399], "direction": "inout"}),
            ("VSS", {"bits": [300], "direction": "inout"}),
            ("VDD", {"bits": [2], "direction": "inout"}),
            ("VDD", {"bits": [300, 302], "direction": "inout"}),
            ("VSS", {"bits": [301], "direction": "input"}),
        ):
            src = example()
            src["ports"][key] = data
            with self.assertRaises(ValueError):
                P.project(NET, src)
        src = example()
        del src["ports"]["VDD"]
        with self.assertRaises(ValueError):
            P.project(NET, src)


if __name__ == "__main__":
    unittest.main()
