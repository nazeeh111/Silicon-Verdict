"""Compare small-kit plans byte for byte with full independent source regeneration."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from manufacturing.records import digest, formatted

from . import acquire, published


class PublishedImages(unittest.TestCase):
    def test_parity(self):
        for mode in published.wire.LAYOUTS:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                plan = acquire.forecast(mode, "example")
                data = formatted(plan)
                path = Path(folder) / "frozen.json"
                path.write_bytes(data)
                check = acquire.open_plan(path, digest(data), standalone=True)
                self.assertEqual(formatted(check), data)
                self.assertEqual(
                    acquire.demo(mode), acquire.demo(mode, standalone=True)
                )
                self.assertFalse(
                    check["physical"] or check["timing_evidence"] or check["approved"]
                )
                self.assertEqual(len(check["expected"]), len(plan["expected"]))
                # A valid hash of a modified prediction is not the published prediction.
                forged = formatted({**check, "image_sha256": "3" * 64})
                path.write_bytes(forged)
                with self.assertRaisesRegex(ValueError, "changed prediction"):
                    acquire.open_plan(path, digest(forged), standalone=True)
                print(mode, digest(data), len(plan["expected"]), flush=True)

    def test_changed_artifacts(self):
        mode = "carrytile"
        files = published.material(mode)
        for k, data in files.items():
            with (
                self.subTest(name=k),
                self.assertRaisesRegex(ValueError, "substitution"),
            ):
                published.audit(mode, {**files, k: data[:-1] + bytes([data[-1] ^ 128])})
        with self.assertRaises(ValueError):
            published.audit("carryfliptile", files)
        with self.assertRaises(ValueError):
            published.material("carrytile/../carrytile")
        with (
            patch.dict(published.PINS[mode], {"manifest_sha256": "f" * 64}),
            self.assertRaises(ValueError),
        ):
            published.material(mode)
        with (
            patch.dict(published.ASIC_MANIFESTS["direct"], {mode: "0" * 64}),
            self.assertRaises(ValueError),
        ):
            published.asic_record(mode, "direct")

    def test_replayed_echo(self):
        mode = "carrytile"
        data = published.material(mode)["frames.json"]
        # Corrupt both archived UART examples in the same way.
        frames = json.loads(data)
        for layer in ("decoded", "logic"):
            frames[layer][0] = frames[layer][1]
        with self.assertRaisesRegex(ValueError, "order"):
            published.check_banks(mode, frames)
        # All individual frames are valid with their CRCs intact. Their order matters.
        frames = json.loads(data)
        frames["sessions"][500:502] = reversed(frames["sessions"][500:502])
        with self.assertRaisesRegex(ValueError, "order"):
            published.check_banks(mode, frames)


if __name__ == "__main__":
    unittest.main()
