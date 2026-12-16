"""Keep both four-program review kits distinct and on hold under altered evidence."""

import json
import tempfile
import unittest
from pathlib import Path

from . import four_check as v
from . import fourway as kit
from .records import digest, formatted


class Packages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kits = {k: kit.payload(k) for k in ("four", "exchange4")}

    def test_roundtrip(self):
        hashes = set()
        for layout, parts in self.kits.items():
            record = json.loads(parts["review.json"])
            groups, fill = v.audit(parts)
            self.assertEqual([len(x) for x in groups.values()], [96, 96])
            self.assertEqual(record["layout"], layout)
            self.assertIs(record["operator_authorized"], False)
            self.assertEqual(record["decision"], "HOLD")
            self.assertEqual(digest(fill), record["diagnostic_gds_sha256"])
            hashes.update((digest(fill), record["gds_sha256"]))
            self.assertNotIn(b"  push:", parts["source/.github/workflows/gds.yaml"])
        self.assertEqual(len(hashes), 4)

    def test_inventory(self):
        for name, parts in self.kits.items():
            for k in (
                "models/routed.v",
                "source/src/project.v",
                "checks/deep.json",
                "checks/drc.json",
                "original/tt_submission.zip",
                "original/repeat.zip",
                "operator/bench/fourway/catalog.json",
                "operator/firmware/fourway.py",
                "diagnostic/loading/network.json.gz",
                "experiment/records/support.json.gz",
                "operator/fpga/four-evidence/linux-x64/"
                + name
                + "/silicon-verdict-fourway.bin",
            ):
                changed = parts | {k: parts[k] + b"\n"}
                with self.subTest(layout=name, entry=k), self.assertRaises(ValueError):
                    v.audit(changed)
                anchors = json.loads(parts["anchors.json"])
                anchors[k] = digest(changed[k])
                with (
                    self.subTest(layout=name, updated=k),
                    self.assertRaises(ValueError),
                ):
                    v.audit(changed | {"anchors.json": formatted(anchors)})
            missing = parts.copy()
            del missing["diagnostic/abutting.json"]
            with self.assertRaises(ValueError):
                v.audit(missing)
            with self.assertRaises(ValueError):
                v.audit(parts | {"fabrication.gds": b"unexpected"})

    def test_no_release(self):
        for name, parts in self.kits.items():
            record = json.loads(parts["review.json"])
            for key, value in (
                ("decision", "READY"),
                ("layout", "exchange4" if name == "four" else "four"),
                ("approval_required", False),
                ("operator_authorized", True),
                ("diagnostic_fabrication_eligible", True),
                ("approved_for_submission", True),
                ("physical_observations", 1),
                ("boundary_allowance_nm", 0),
            ):
                with self.subTest(layout=name, key=key), self.assertRaises(ValueError):
                    v.audit(parts | {"review.json": formatted(record | {key: value})})

    def test_duplicate_or_corrupt_listing(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder).resolve()
            body = b"HOLD"
            (p / "status").write_bytes(body)
            line = f"{digest(body)}  status\n"
            (p / "SHA256SUMS").write_text(line)
            self.assertEqual(v.read(p)["status"], body)
            for listing in (
                line * 2,
                line.replace("  status", "  ../elsewhere"),
                f"{'0' * 64}  status\n",
            ):
                (p / "SHA256SUMS").write_text(listing)
                with self.assertRaises(ValueError):
                    v.read(p)
