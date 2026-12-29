"""Controls on the exact issued kit. No network, external tools or device access."""

import json
import tempfile
import unittest
import zlib
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

from ...pair import replay
from . import make
from . import review as lab


class Portable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = make.checked()
        cls.manifest = cls.files["inventory.json"]
        cls.seal = lab.sha(cls.manifest)
        cls.items = {
            n: b
            for n, b in cls.files.items()
            if n not in ("inventory.json", "review.py")
        }

    def test_offline_reader(self):
        self.assertEqual(len(self.files), 92)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / "download"
            make.write(root, self.files)
            self.assertEqual(lab.read(root, self.seal), self.items)
            with patch.object(lab, "HERE", root):
                requests, data = lab.samples(self.items, replay)
                self.assertEqual(len(data), sum(lab.COUNTS) * 232)
                self.assertEqual(len(requests), 2400 * 744)
                with self.assertRaisesRegex(ValueError, "response stream"):
                    lab.samples(
                        {**self.items, "scans.bin.z": self.items["scans.bin.z"] + b"X"},
                        replay,
                    )
            with self.assertRaisesRegex(ValueError, "new output"):
                make.write(root, self.files)
            reader = root / "review.py"
            reader.write_bytes(reader.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "reader changed"):
                lab.read(root, self.seal)
            reader.write_bytes(self.files["review.py"])
            (root / "cells/ff.lib").write_bytes(self.items["cells/ss.lib"])
            with self.assertRaisesRegex(ValueError, "cells/ff.lib"):
                lab.read(root, self.seal)

    def test_native_windows_directory_keys(self):
        path = "tt_um_sv_e_dn/final/lib/fast/cell.lib"
        with patch.object(lab, "Path", PureWindowsPath):
            self.assertEqual(
                lab.allowed_dirs([path]),
                {
                    "tt_um_sv_e_dn",
                    "tt_um_sv_e_dn/final",
                    "tt_um_sv_e_dn/final/lib",
                    "tt_um_sv_e_dn/final/lib/fast",
                },
            )

    def test_only_clock_owner_edits(self):
        top = lab.NAMES[0]
        node = {"instance": "", "cell": lab.OLD, "pin": "clk"}
        row = {"source_clock_path": [node], "target_clock_path": [node], "slack": 0.051}
        raw = lab.formatted({"checks": [row]})
        before = {"check.json": raw, "q.rpt": b"ok"}
        after = {
            "check.json": raw.replace(lab.OLD.encode(), top.encode()),
            "q.rpt": b"ok",
        }
        self.assertEqual(lab.compare_pair(top, before, after), 1)
        for wrong in (
            {"q.rpt": b"ok"},
            {**after, "q.rpt": b"changed"},
            {**after, "check.json": after["check.json"].replace(b"0.051", b"0.052")},
        ):
            with self.assertRaises(ValueError):
                lab.compare_pair(top, before, wrong)
        with self.assertRaisesRegex(ValueError, "unexpected input clock"):
            lab.changed_clocks(raw.replace(b'"clk"', b'"D"'), top)
        with self.assertRaisesRegex(ValueError, "unexpected original top"):
            lab.changed_clocks(lab.formatted({"checks": [row], "extra": lab.OLD}), top)

    def test_claims_or_added_files(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / "kit"
            root.mkdir()
            header = root / "inventory.json"
            for key, val in (
                ("integrated", True),
                ("decision", "ready"),
                ("fabrication_approval", 0),
                ("measurements", False),
                ("device", True),
            ):
                raw = lab.formatted({**json.loads(self.manifest), key: val})
                header.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, "unsupported claim"):
                    lab.read(root, lab.sha(raw))
            with self.assertRaisesRegex(ValueError, "inventory digest"):
                lab.read(root, self.seal)
            header.write_bytes(self.manifest)
            with self.assertRaisesRegex(ValueError, "missing files"):
                lab.read(root, self.seal)
            (root / "program.sh").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "unexpected file"):
                lab.read(root, self.seal)

    def test_not_an_extractor(self):
        # Reject traversal, case collisions and a fabricated directory.
        for names in (
            ["../note"],
            ["/tmp/n"],
            ["x\\x"],
            ["both.gds", "Both.gds"],
            ["x//z"],
            ["x."],
            [".meta"],
        ):
            with (
                self.subTest(names=names),
                self.assertRaisesRegex(ValueError, "archive member"),
            ):
                make.decode(make.pack(dict.fromkeys(names, b"data")))
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / "kit"
            root.mkdir()
            (root / "inventory.json").write_bytes(self.manifest)
            (root / "both.gds").symlink_to(root / "inventory.json")
            with self.assertRaisesRegex(ValueError, "symlink"):
                lab.read(root, self.seal)

    def test_restore_original_net_and_geometry(self):
        sources = lab.layouts(self.items)
        for i, t in enumerate(lab.NAMES):
            net = sources[i][f"submission/{lab.OLD}.v"]
            restored = self.items[f"{t}/submission/{t}.v"]
            # Only the module header is a legal text edit.
            self.assertGreater(net.count(lab.OLD.encode()), 16)
            self.assertEqual(
                net.count(lab.OLD.encode()), restored.count(lab.OLD.encode()) + 1
            )
            self.assertNotEqual(net.replace(lab.OLD.encode(), t.encode()), restored)
        a, b = lab.NAMES
        for key, alt in (
            (f"{a}/submission/{a}.gds", f"{b}/submission/{b}.gds"),
            (f"origins/{b}.oas", f"origins/{a}.oas"),
            ("both.gds", f"{a}/submission/{a}.gds"),
            (f"origins/{a}.json", f"origins/{b}.json"),
        ):
            with self.assertRaises(ValueError):
                lab.layouts({**self.items, key: self.items[alt]})

    def test_same_reports_are_not_same_controls(self):
        doc, scripts = lab.timing(self.items)
        for row in doc["rows"]:
            self.assertEqual(len(set(row["reports"].values())), 1)
            queries = scripts[row["top"]]
            self.assertEqual(len(set(queries.values())), 5)
            for k in ("1", "2", "3"):
                with self.assertRaisesRegex(ValueError, "control setting"):
                    lab.controls({**queries, k: queries["0"]}, row["top"])
            with self.assertRaisesRegex(ValueError, "linked top"):
                lab.controls(
                    {**queries, "base": queries["base"].replace(row["top"], lab.OLD)},
                    row["top"],
                )

    def test_missing_and_swapped_corner_reports(self):
        doc, _ = lab.timing(self.items)
        a, b = doc["rows"][:2]
        for view, key in (
            ("parent", "unrestricted_original"),
            ("base", "unrestricted"),
        ):
            lab.compare_reports(a, view, a[key])
            missing = a[key].copy()
            missing.pop("annotation.rpt")
            for reports in (missing, b[key]):
                with self.assertRaisesRegex(ValueError, "report mismatch"):
                    lab.compare_reports(a, view, reports)
        with self.assertRaisesRegex(ValueError, "directed report mismatch"):
            lab.compare_reports(a, "3", {str(i): "0" * 64 for i in range(14)})
        with self.assertRaisesRegex(ValueError, "Liberty input"):
            lab.timing({**self.items, "cells/tt.lib": self.items["cells/ss.lib"]})

    def test_silent_clock_fault_needs_a_witness(self):
        data = zlib.decompress(self.items["scans.bin.z"])
        n = 8
        expected = data[: 108 * n]
        replies = data[-232 * n : -124 * n]
        edges = data[-124 * n :]
        self.assertEqual(replies, expected)
        replay.compare(5, replies, expected, edges)
        with self.assertRaisesRegex(ValueError, "unexpected discrepancy"):
            replay.compare(
                5, replies, expected, data[2400 * 108 : 2400 * 108 + 124 * n]
            )
        with self.assertRaisesRegex(ValueError, "unexpected edge shape"):
            replay.compare(5, replies, expected, edges[:-1] + bytes([edges[-1] + 1]))


if __name__ == "__main__":
    unittest.main()
