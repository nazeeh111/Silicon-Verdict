"""Reject perimeters, gaps and layer-purpose mistakes without a PDK."""

import unittest
from struct import pack

from manufacturing.density import combine, place
from manufacturing.extraction import macro
from manufacturing.records import TOP, digest, formatted

from . import control
from . import selection as S


class Control(unittest.TestCase):
    def test_streams(self):
        d = control.decision()
        self.assertEqual(set(d["streams"]), {"bare", "filler", "drawing"})
        self.assertEqual(len(set(d["streams"].values())), 3)
        self.assertEqual(d["target_nm2"] - d["status"]["coverage_nm2"], 10284240)
        # Minimal binary record sequence, sufficient only to test preservation.
        name = TOP.encode()
        name += b"\0" * (len(name) % 2)
        raw = (
            pack(">HH", len(name) + 4, 0x0606)
            + name
            + pack(">HHHH", 4, 0x0700, 4, 0x0400)
        )
        levels = {k: [] for k in place.LEVELS}
        levels["M2"] = [(420, 420, 1420, 1420)]
        blob, step = place.insert(raw, levels)
        info = {
            "original": digest(raw),
            "diagnostic": digest(blob),
            "insert": step,
            "layers": {
                k: {"count": len(row), "rectangles_sha256": digest(formatted(row))}
                for k, row in levels.items()
            },
        }
        streams = macro.controls(info, raw, blob)
        self.assertEqual(
            sum(x != y for x, y in zip(streams["drawing"], blob, strict=True)), 1
        )
        bad = bytearray(blob)
        bad[step["position"] + 15] = 21
        a, b = step["position"], step["length"]
        forged = {
            **info,
            "diagnostic": digest(bad),
            "insert": {**step, "sha256": digest(bad[a : a + b])},
        }
        with self.assertRaises(ValueError):
            macro.controls(forged, raw, bytes(bad))
        bad = bytearray(blob)
        bad[-1] ^= 1
        with self.assertRaises(ValueError):
            macro.controls({**info, "diagnostic": digest(bad)}, raw, bytes(bad))

    def test_clearance(self):
        a = (420, 420, 1420, 1420)
        b = (1720, 1715, 2720, 2715)
        self.assertEqual(S.edge([a]), 420)
        combine.verify([a, b], [], 4000, 4000)
        bad = (1715, 1715, 2715, 2715)
        for boxes, wires in [
            ([a, bad], []),
            ([a], [bad]),
            ([(415, 420, 1415, 1420)], []),
            ([(420, 420, 1415, 1420)], []),
            ([(421, 420, 1421, 1420)], []),
        ]:
            with self.subTest(boxes=boxes, wires=wires), self.assertRaises(ValueError):
                combine.verify(boxes, wires, 4000, 4000)


if __name__ == "__main__":
    unittest.main()
