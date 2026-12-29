"""Test the original pinned STA commands on a new real register census."""

import json
import unittest

from asic.carryspan import timing as t
from manufacturing.records import digest, formatted

from ..encoded.layout import capture
from . import delivery, timing


class Timing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mode = "carrytile-b112"
        cls.doc = json.loads((delivery.STORE / cls.mode / "delivery.json").read_bytes())
        cls.reg = cls.doc["registers"]

    def test_all_views(self):
        cmds = capture.commands(self.doc)
        self.assertEqual(len(set(cmds.values())), 21)
        for view, mask in capture.VIEWS:
            query = capture.program(self.reg, view, mask)
            self.assertEqual(digest(query.encode()), cmds[capture.name(view, mask)])
            for disabled in (
                "set_false_path",
                "set_multicycle_path",
                "set_clock_uncertainty",
                "create_clock",
            ):
                self.assertNotIn(disabled, query)
            self.assertIn("read_sdc", query)
            self.assertIn("read_spef", query)
            if view == "base":
                self.assertNotIn("set_case_analysis", query)
            else:
                self.assertIn(
                    "arithmetic_gate" if view == "arithmetic" else "bypass_gate", query
                )

    def test_query_binding(self):
        info = timing.identity(self.mode, "tt", self.doc, {}, b"test")
        self.assertEqual(info["delivery_sha256"], digest(formatted(self.doc)))
        with self.assertRaisesRegex(ValueError, "query does not match"):
            timing.identity("carrytile-b108", "tt", self.doc, {}, b"test")
        with self.assertRaisesRegex(ValueError, "query does not match"):
            timing.identity(
                self.mode,
                "tt",
                {**self.doc, "registers": {**self.reg, "direct_bypass_stage": 108}},
                {},
                b"test",
            )

    def test_no_legacy_fallback(self):
        for wrong in (None, 108):
            with self.assertRaisesRegex(ValueError, "bypass depth"):
                t.directed({}, self.reg, "bypass", direct_bypass=wrong)
        with self.assertRaisesRegex(ValueError, "held reports"):
            t.directed({}, self.reg, "bypass", direct_bypass=112)


if __name__ == "__main__":
    unittest.main()
