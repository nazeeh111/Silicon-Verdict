"""The only change after selecting the taps must be the alternative solver."""

import unittest

from characterization.transient import cone
from manufacturing.records import digest

from . import joint, matrix, recording


class Selection(unittest.TestCase):
    def test_clock(self):
        text = "Using KLU as Direct Linear Solver\r Reference value :  1.002e-08\r"
        a = matrix.progress(text)
        self.assertEqual(a["messages"], [matrix.SELECTED])
        self.assertEqual(a["last_fs"], 10020000)
        self.assertIsNone(matrix.progress("Initializing")["last_fs"])

    def test_real_decks(self):
        primary = cone.evidence.record("two", False)
        nets = {k: joint.circuit(primary, k) for k in joint.SIZES}
        names = set()
        for name, r in recording.table().items():
            body, cols, meta = joint.configure(
                nets[r["size"]], r["corner"], r["size"], r["mode"]
            )
            self.assertEqual(digest(body.encode()), r["original_sha256"])
            selective = joint.restrict_recording(body, cols, meta)
            expected = matrix.change(name, selective)
            self.assertEqual(expected.replace(".option klu\n", ""), selective)
            self.assertEqual(digest(selective.encode()), r["selective_sha256"])
            self.assertEqual(len(cols), int(r["signals"]))
            with self.assertRaisesRegex(ValueError, "scheduled"):
                matrix.change(name, body)
            with self.assertRaisesRegex(ValueError, "scheduled"):
                matrix.change(name, expected)
            test = {
                "matrix": matrix.metadata(selective),
                "matrix_log": matrix.progress(matrix.SELECTED),
            }
            self.assertEqual(matrix.replay(name, selective, test), expected)
            test["matrix_log"]["messages"] = []
            with self.assertRaisesRegex(ValueError, "unverified"):
                matrix.replay(name, selective, test)
            names.add(digest(expected.encode()))
        self.assertEqual(len(names), 18)
