"""Fail closed on a damaged response, a swapped artifact or a false evidence class."""

import tempfile
import unittest
from pathlib import Path

from manufacturing.records import formatted

from . import public_replay as audit
from . import responses


class Archives(unittest.TestCase):
    def test_inventory(self):
        self.assertEqual(set(audit.RUNS), set(responses.GROUPS))
        self.assertEqual(len({pin["run"] for pin in audit.RUNS.values()}), 4)
        self.assertEqual(len({pin["id"] for pin in audit.RUNS.values()}), 4)
        self.assertEqual(sum(audit.COUNTS.values()), 20311560)
        self.assertEqual(sum(len(audit.inspect(g)) for g in audit.RUNS), 90)

    def test_replacement(self):
        group = "fpga"
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            target = base / (group + ".zip")
            source = bytearray((audit.HOME / target.name).read_bytes())
            source[len(source) // 2] ^= 1
            target.write_bytes(source)
            with self.assertRaisesRegex(ValueError, "archive digest"):
                audit.read(group, base)
            target.write_bytes((audit.HOME / "matched.zip").read_bytes())
            with self.assertRaisesRegex(ValueError, "file size or type"):
                audit.read(group, base)

    def test_evidence_and_reads(self):
        files = audit.read("fpga")
        del files["summary.json"]
        name = next(n for n in files if n.endswith("pins.z.bin"))
        with self.assertRaisesRegex(ValueError, "damaged reply"):
            responses.overview("fpga", {**files, name: files[name] + b"trailer"})
        name = next(n for n in files if n.endswith("forecast.json"))
        with self.assertRaisesRegex(ValueError, "classification"):
            responses.overview(
                "fpga",
                {
                    **files,
                    name: formatted(
                        {"physical": True, "approved": False, "decision": "HOLD"}
                    ),
                },
            )


if __name__ == "__main__":
    unittest.main()
