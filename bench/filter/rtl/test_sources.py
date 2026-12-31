"""Adversarial preparation cases using the installed toolchain and the real runner."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
GOLD = BASE / "cases" / "clamp" / "Extended.sv"


class BeforeRouting(unittest.TestCase):
    def check_failure(self, source, name, want):
        self.assertNotEqual(source, GOLD.read_text())
        with tempfile.TemporaryDirectory(prefix="rtl-check-") as temp:
            bad = Path(temp) / (name + ".sv")
            bad.write_text(source)
            work = Path(temp) / "out"
            p = subprocess.run(
                [sys.executable, "-IB", BASE / "run.py", "solve", work, GOLD, bad],
                capture_output=True,
                text=True,
                check=False,
                timeout=1200,
            )
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn("ABSTAIN.", p.stderr)
            self.assertIn(want, p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            self.assertFalse(any(work.rglob("timing.json")))
            self.assertFalse(any(work.rglob("map.json")))
            self.assertFalse((work / "freeze.json").exists())
            self.assertFalse((work / "trail").exists())
            path = work / name / "counterexample.json"
            return json.loads(path.read_bytes()) if path.exists() else None

    def test_one_error_in_524288(self):
        proof = self.check_failure(
            GOLD.read_text().replace(
                "assign overflow = too_high | small_value;",
                "assign overflow = (too_high | small_value) ^ ({sub, b, a} == 19'h5ab21);",
            ),
            "OnlyOne",
            "overflow expected 1, got 0",
        )
        self.assertEqual(
            proof,
            {
                "different": ["overflow"],
                "word_hex": "0x5ab21",
                "input": {"a": -223, "b": 213, "sub": 1},
                "reference": {"result": -256, "overflow": 1},
                "implementation": {"result": -256, "overflow": 0},
            },
        )

    def test_port_mismatch(self):
        self.check_failure(
            GOLD.read_text().replace("input sub", "input [1:0] sub"),
            "Mismatch",
            "different port names",
        )

    def test_state(self):
        self.check_failure(
            GOLD.read_text().replace(
                "wire signed [9:0] value = sub ? a - b : a + b;",
                "reg signed [9:0] value; always @(posedge sub) value <= a + b;",
            ),
            "State",
            "combinational logic",
        )

    def test_indeterminate_flag(self):
        self.check_failure(
            GOLD.read_text().replace(
                "assign overflow = too_high | small_value;",
                "assign overflow = a==9'h1ff ? 1'bx : (too_high | small_value);",
            ),
            "UnknownBit",
            "undefined",
        )

    def test_reserved_output_name(self):
        self.check_failure(GOLD.read_text() + "\n", "Select", "Reserved names")


if __name__ == "__main__":
    unittest.main()
