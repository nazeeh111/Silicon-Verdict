"""Check all stopping rules and negative controls on the four dictionaries."""

import unittest

from . import fixed, parity, pin_record, pins, sequence


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = sequence.Dictionary("remap_exchange")
        cls.words = cls.bank.codes[19]

    def read(self, kind, items):
        return self.bank.read(
            kind, list(zip(sequence.INPUTS[: len(items)], items, strict=True))
        )

    def test_known_failure(self):
        self.assertIn((22, 0), self.bank.groups[19])
        self.assertEqual(self.read("detect", self.words[:3]), "different function")
        self.assertEqual(
            self.read("detect", self.bank.codes[0][:3]), "healthy function"
        )
        for kind, size in sequence.TARGETS.items():
            if kind != "detect":
                self.assertIn((22, 0), self.read(kind, self.words[:size]))

    def test_reject(self):
        data = list(self.words)
        data[0] = data[2] = None
        for k, size in sequence.TARGETS.items():
            with self.assertRaisesRegex(ValueError, "loss outside"):
                self.read(k, data[:size])
        with self.assertRaisesRegex(ValueError, "malformed"):
            self.read("wrong", [b"z", *data[1:]])
        with self.assertRaisesRegex(ValueError, "stopping"):
            self.read("loss", self.words)
        with self.assertRaisesRegex(ValueError, "unknown"):
            sequence.Dictionary("new design")
        trace = list(zip(sequence.INPUTS[:6], self.words[:6], strict=True))
        with self.assertRaisesRegex(ValueError, "wrong query"):
            self.bank.read("clean", trace[::-1])
        with self.assertRaisesRegex(ValueError, "unsupported"):
            self.read("detect", [bytes(range(8))] * 3)

    def test_tie_and_silent_error(self):
        d = list(self.words[:8])
        d[1] = None
        self.assertIn((22, 0), self.read("loss", d))
        d = list(self.words)
        d[8] = bytes(range(8))
        self.assertIn((22, 0), self.read("wrong", d))
        d[10] = bytes(range(8))
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            self.read("wrong", d)

    def test_lower(self):
        with self.assertRaisesRegex(ValueError, "overlap"):
            fixed.lower([1, 1, 2, 4], [])
        with self.assertRaisesRegex(ValueError, "fifth"):
            fixed.lower([1, 2, 4, 8], [16])
        a = (bytes(65536),) * 8
        b = (*a[:7], b"\x01" + bytes(65535))
        with self.assertRaisesRegex(ValueError, "unverified reduction"):
            fixed.support(a, b)

    def test_characterization(self):
        parity.compare()
        self.assertFalse(parity.test("four", (9, 11), 79))
        self.assertTrue(parity.test("exchange4", (22, 0), 266))

    def test_pins(self):
        result = pin_record.verify("four", "verilator")
        record = result["trials"][1]
        self.assertEqual(record["full_equality_by_probe"], [True] * 4 + [False])
        self.assertTrue(record["strict_preflight_pass"])
        self.assertTrue(record["supplement_arithmetic_changes"])
        self.assertEqual(record["observations"][-1]["changes"], [6, 9])

    def test_traces(self):
        rows = pins.panels("four")[0]
        data = (pin_record.BASE / "four/iverilog/process-01.txt").read_bytes()
        for wrong in (
            data.replace(b"CAUGHT 17", b"CAUGHT 11"),
            data[:-104],
            data.replace(b"FRAME ", b"FRAME X", 1),
        ):
            with self.assertRaises(ValueError):
                pins.decode("iverilog", wrong, rows)
