"""Fault controls for the additional, conditional input assignment."""

import unittest

from . import check, control


class Controller(unittest.TestCase):
    def test_expected_columns_are_separate(self):
        for mode in check.MODES:
            wire = check.history(mode, check.programs()[1]["new"])[2]
            entries = [(1, 2, i, "n" + str(i)) for i in range(22)]
            # Independently constructed vectors for the labeling routine,
            # not a configuration simulation.
            values = b"".join(
                bytes((wire[x + 4], wire[x + 3], 1 + 2 * (x % 148 == 0)))
                for x in range(0, len(wire), 74)
            )
            rows = control.label(entries, values, wire)
            names = control.validate_labels(rows)
            self.assertEqual(names["n16"], "armed")
            self.assertEqual(names["n17"], "token")
            self.assertEqual(names["n4"], "a4")
            self.assertEqual(names["n11"], "cmd3")
            self.assertEqual(names["n15"], names["n19"])
            # A single bit flip is enough to reject a wrong input.
            for i in range(22):
                trial = bytearray(values)
                trial[i // 8] ^= 1 << (i % 8)
                with self.assertRaises(ValueError):
                    control.validate_labels(control.label(entries, trial, wire))
            rows[2]["q"] = rows[3]["q"]
            with self.assertRaises(ValueError):
                control.validate_labels(rows)

    def test_bad_log(self):
        body = "abc\nARM 123456\nrst\nq\n" * 20 + "1\n2\n3\n"
        original, values = control.split(body)
        self.assertEqual(values, bytes.fromhex("563412") * 20)
        self.assertEqual(original, "abc\nrst\nq\n" * 20 + "1\n2\n3\n")
        for bad in (
            body[4:],
            body[:-1],
            body + "\n",
            body.replace("123", "400"),
            body.replace("6", "x"),
        ):
            with self.assertRaises(ValueError):
                control.split(bad)
        with self.assertRaises(ValueError):
            control.insert(b"abc", [])
        with self.assertRaises(ValueError):
            control.controls("wire n1;")


if __name__ == "__main__":
    unittest.main()
