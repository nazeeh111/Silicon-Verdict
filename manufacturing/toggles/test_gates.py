"""Check the gate readout order and strict handling of missing or unknown states."""

import unittest

from . import gates


class Words(unittest.TestCase):
    def test_order_and_mutations(self):
        planes = {"a": (0b10, 0b01), "b": (0b11, 0b10)}
        valid = b"01\n10\n11\n01\n"
        gates.verify_words(valid, planes, 2)
        for broken in (
            valid[3:] + valid[:3],
            valid[:-1],
            valid + b"\n",
            valid.replace(b"1", b"X", 1),
            valid.replace(b"1", b"0", 1),
            valid.replace(b"1", b"\n", 1),
            valid.replace(b"\n", b" ", 1),
        ):
            self.assertRaises(ValueError, gates.verify_words, broken, planes, 2)
        self.assertRaises(ValueError, gates.verify_words, valid, planes, 1)
        self.assertRaises(ValueError, gates.verify_words, b"", planes, 0)

    def test_digest_distinguishes_pin_name_order_and_polarity(self):
        base = {"a": (1, 2), "b": (2, 1)}
        self.assertEqual(gates.key(base), gates.key({"b": (2, 1), "a": (1, 2)}))
        for other in ({"c": (1, 2), "b": (2, 1)}, {"a": (2, 1), "b": (1, 2)}):
            self.assertNotEqual(gates.key(base), gates.key(other))


if __name__ == "__main__":
    unittest.main()
