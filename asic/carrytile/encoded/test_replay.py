"""Regression and adversarial checks using the published six simulations."""

import json
import tempfile
import unittest
import zlib
from itertools import product
from pathlib import Path

from . import replay as a


class PinArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.targets = a.indices()
        cls.base = a.RECORDS / "carrytile-8"
        cls.gates, cls.meta = a.capture(cls.base, "mapped", "carrytile", 8)

    def test_all_orders_and_challenges(self):
        for (mode, width), reference, difficult in zip(
            product(a.ORDERS, a.WIDTHS),
            (89, 255, 256, 113, 255, 256),
            (0, 16, 66) * 2,
            strict=True,
        ):
            with self.subTest(mode=mode, width=width):
                counts = a.verify(mode, width, self.targets)
                self.assertEqual(counts["reference/tt/arithmetic/both"], reference)
                for corner in a.CORNERS:
                    for branch in ("arithmetic", "bypass"):
                        self.assertEqual(
                            counts[f"challenge/{corner}/{branch}/both"], difficult
                        )
                        # A split pair reveals one fault after either command.
                        # Complement individual bits, never the AND of both.
                        split = int(mode == "carryfliptile" and width == 8)
                        prefix = f"challenge/{corner}/{branch}"
                        self.assertEqual(
                            counts[prefix + "_held/both"], 66 - difficult - split
                        )
                        self.assertEqual(
                            counts[prefix + "/detected"], 2 * difficult + split
                        )
                        self.assertEqual(
                            counts[prefix + "_held/detected"],
                            132 - 2 * difficult - split,
                        )

    def test_mirrored_mutants_with_consistent_digests(self):
        # A checksum-only reader would accept each case. Also mirror each
        # change so that scanning in the reverse direction will not catch it.
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / self.base.name
            dest.mkdir()
            for name in ("rtl.bin.z", "rtl.json"):
                (dest / name).write_bytes((self.base / name).read_bytes())
            for scan, byte, expected in (
                (2, 4, "retained position"),
                (4, 0, "retained position"),
                (2, 0, "retained position"),
                (4, 4, "retained position"),
                (3, 20, "release"),
                (5, 26, "release"),
            ):
                with self.subTest(scan=scan, byte=byte):
                    altered = bytearray(self.gates)
                    altered[54 * scan + byte] ^= 1
                    altered[54 * scan + 53 - byte] ^= 1
                    (dest / "mapped.bin.z").write_bytes(zlib.compress(altered, 1))
                    doc = {**self.meta, "raw": a.sha(altered)}
                    (dest / "mapped.json").write_text(
                        json.dumps(doc, indent=2, sort_keys=True) + "\n"
                    )
                    with self.assertRaisesRegex(ValueError, expected):
                        a.verify("carrytile", 8, self.targets, directory=Path(d))

    def test_tier_cannot_be_relabelled(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "mapped.bin.z").write_bytes(
                (self.base / "mapped.bin.z").read_bytes()
            )
            for key, value in (
                ("physical", True),
                ("decision", "PASS"),
                ("approved", 0),
                ("clocks", 36319),
                ("evidence", "silicon"),
                ("injections", 0),
                ("registration", "latest"),
                ("width", 32),
            ):
                with self.subTest(key=key):
                    doc = {**self.meta, key: value}
                    (folder / "mapped.json").write_text(
                        json.dumps(doc, sort_keys=True, indent=2) + "\n"
                    )
                    with self.assertRaisesRegex(ValueError, "receipt " + key):
                        a.capture(folder, "mapped", "carrytile", 8)

    def test_cross_platform_comparison(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / self.base.name
            folder.mkdir()
            for phase in ("mapped", "rtl"):
                data, r = a.capture(self.base, phase, "carrytile", 8)
                (folder / (phase + ".bin.z")).write_bytes(zlib.compress(data, 1))
                r["tools"]["vvp"] += " (alternate build)"
                (folder / (phase + ".json")).write_text(
                    json.dumps(r, sort_keys=True, indent=2) + "\n"
                )
            a.verify("carrytile", 8, self.targets, compare=Path(d))
            r["inputs"]["dut.v"] = "0" * 64
            (folder / "rtl.json").write_text(
                json.dumps(r, sort_keys=True, indent=2) + "\n"
            )
            with self.assertRaisesRegex(ValueError, "replay receipt"):
                a.verify("carrytile", 8, self.targets, compare=Path(d))

    def test_stream_boundaries(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "trace"
            compressed = (self.base / "mapped.bin.z").read_bytes()
            for body in (
                compressed[:-1],
                compressed + zlib.compress(b""),
                compressed + b"\0",
                zlib.compress(self.gates[:-1]),
                zlib.compress(self.gates + b"\0"),
            ):
                path.write_bytes(body)
                with self.assertRaisesRegex(ValueError, "envelope"):
                    a.stream(path, len(self.gates))


if __name__ == "__main__":
    unittest.main()
