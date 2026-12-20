"""Check actual program identities, private addresses, held command and proof sensitivity."""

import json
import unittest
from collections import Counter
from itertools import combinations

from asic.carryspan import stage as parent

from . import stage as t


class Study(unittest.TestCase):
    def test_pinned_sources(self):
        self.assertEqual(t.manifest(), t.LOCK.read_bytes())
        self.assertEqual(parent.manifest(), parent.LOCK.read_bytes())
        spec = json.loads(t.LOCK.read_bytes())
        self.assertEqual(len(spec["stimuli"]), 104)
        self.assertEqual(len(spec["taps"]), 16)
        self.assertEqual(spec["taps"][-1], 140)
        self.assertEqual(spec["fork_stage"], 112)
        self.assertFalse(spec["physical"] or spec["approved"])

    def test_balanced(self):
        orders = [t.methods(m) for m in t.MODES]
        self.assertEqual(len(orders), 6)
        self.assertCountEqual(
            [tuple(sorted(o)) for o in orders], list(combinations(range(3), 2)) * 2
        )
        for column in zip(*orders, strict=True):
            self.assertEqual(Counter(column), Counter({0: 2, 1: 2, 2: 2}))
        for a, b in zip(t.MODES[::2], t.MODES[1::2], strict=True):
            self.assertEqual(t.methods(a), t.methods(b)[::-1])
            self.assertEqual(a.replace("carry", "carryflip"), b)

    def test_interface(self):
        for mode in t.MODES:
            with self.subTest(mode=mode):
                data = t.files(mode)
                src = data["src/project.v"]
                config = json.loads(data["src/config.json"])
                self.assertEqual(config["PL_TARGET_DENSITY_PCT"], 76)
                self.assertEqual(config["CLOCK_PERIOD"], 125)
                self.assertIn('tiles: "1x1"', data["info.yaml"])
                self.assertEqual(src.count("reg [31:0] q"), 2)
                self.assertEqual(src.count("sg13cmos5l_dlygate4sd3_1 delay_"), 140)
                for lane, identity in enumerate(t.methods(mode)):
                    self.assertIn(f"sv_{t.PROGRAMS[identity]} lane_{lane}(", src)
                    self.assertIn(f"capture && setting[{identity}]", src)
                for i in range(16):
                    self.assertEqual(f"8'h{i:02x}: uo_out=q" in src, i < 8)
                    self.assertEqual(f"op==8'h{128 + i:02x}" in src, i < 8)
                self.assertIn(t.SIGNATURE, data["test/xunit.py"])
                self.assertIn("guard(8,0)", data["test/tb.sv"])
                self.assertIn("guards!=18", data["test/tb.sv"])
                self.assertIn("checks!=15776", data["test/tb.sv"])
        with self.assertRaises(ValueError):
            t.files("carryjoint")


if __name__ == "__main__":
    unittest.main()
