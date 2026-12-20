"""Run the real port reader on corrupted copies of the first public simulation."""

import json
import unittest

from . import direct, pin_archive, probe_check


class Record(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mode = "carrytile"
        cls.support = pin_archive.read(cls.mode)
        cls.doc = direct.load(cls.mode)[cls.mode]

    def test_raw_faults(self):
        paths = self.doc["paths"]["ff-rise-bypass"]
        shared = int(paths[0][0], 16)
        for row in paths:
            shared &= int(row[0], 16)
        self.assertTrue(shared)
        bank = list(self.doc["banks"])
        pins = list(self.doc["pins"])
        bank[1] = "00" * 19
        # Entry two is the inhibited rising bypass with k=0.
        # Change a port common to every bypass path for the fast corner.
        pins[2] = format(int(pins[2], 16) ^ (shared & -shared), f"0{len(pins[2])}x")
        result = probe_check.validate(
            self.mode, {**self.doc, "banks": bank, "pins": pins}, self.support
        )
        self.assertEqual(result["totals"]["bank_errors"], 1)
        self.assertEqual(result["totals"]["control_differences"], 1)
        self.assertGreaterEqual(result["totals"]["bypass_errors"], 64)
        self.assertEqual(
            {x[0] for x in result["differences"]}, {"bank", "inhibited", "path"}
        )

    def test_changed_identity(self):
        for k, v in (
            ("physical", True),
            ("plan", "0" * 64),
            ("pins", self.doc["pins"][1:]),
            ("banks", ["z" * 38] + self.doc["banks"][1:]),
            ("traces", dict.fromkeys(self.doc["traces"], "changed")),
        ):
            with self.subTest(field=k), self.assertRaises(ValueError):
                probe_check.validate(self.mode, {**self.doc, k: v}, self.support)

    def test_same_examples(self):
        d = json.loads((direct.HERE / "results.json").read_bytes())
        rows = direct.examples(d["reports"])
        self.assertEqual(rows, d["examples"])
        self.assertTrue(all(t[-1] for t in rows))
        self.assertEqual(d["totals"]["paired_paths"], 228096)
        sample = d["reports"][self.mode]["examples"][0][2]["default"]
        sample[0] += 1
        self.assertEqual(sum(not t[-1] for t in direct.examples(d["reports"])), 1)
