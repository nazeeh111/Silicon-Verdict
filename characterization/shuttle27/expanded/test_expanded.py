"""Negative controls for the grid, challenge, archive and independent replay."""

import base64
import csv
import json
import unittest
import zlib
from unittest.mock import patch

from manufacturing.records import formatted

from . import checker as c
from . import independent as check
from . import layout as grid


class Grid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page, cls.layout = grid.read()
        cls.free = {p for p, kind in cls.layout.items() if kind == "F"}
        cls.anchors = {k: grid.fits(cls.free, k) for k in grid.TYPES}

    def test_availability_is_separate_from_selection(self):
        self.assertEqual(len(self.free), 186)
        positions = {
            grid.address(p): p
            for p in grid.GRID
            if grid.selector(p)[0] not in grid.INACTIVE
        }
        self.assertEqual(len(positions), 480)
        self.assertEqual(
            set(positions),
            {
                i
                for i in range(1024)
                if (i & 31) < 20 and (i >> 5) in set(range(28)) - {2, 5, 10, 12}
            },
        )
        self.assertTrue(grid.SYSTEM.isdisjoint(self.free))
        for i in (0, 1):
            self.assertIn(positions[i], grid.SYSTEM)
        self.assertEqual(
            len({i >> 5 for i, p in positions.items() if p in self.free}), 10
        )
        with self.assertRaises(ValueError):
            grid.address((10, 13))

    def test_reallocated_cell_and_bad_orientation(self):
        with (grid.ROOT / "map.csv").open() as f:
            rows = list(csv.reader(f))[1:]
        with self.assertRaisesRegex(ValueError, "overlap"):
            grid.grid([*rows, rows[-1]], self.page)
        next(r for r in rows if r[4] == "R")[4] = "F"
        with self.assertRaisesRegex(ValueError, "availability"):
            grid.grid(rows, self.page)
        with self.assertRaisesRegex(ValueError, "orientation"):
            grid.orient([])

    def test_footprints_and_aliases(self):
        table, screen = grid.estimate()
        self.assertEqual(table, grid.ANCHORS.read_bytes())
        self.assertEqual(formatted(screen), grid.SCREEN.read_bytes())
        self.assertFalse(screen["sizes"]["2x1"]["digital_template"])
        for name, locations, unique, pairs, mirror in (
            ("1x1", 186, 186, 15525, 86),
            ("1x2", 150, 75, 2775, 35),
            ("2x1", 166, 166, 12357, 76),
            ("2x2", 134, 67, 2152, 31),
        ):
            item = screen["sizes"][name]
            self.assertEqual(
                (
                    item["anchors"],
                    item["footprints"],
                    item["pairs"],
                    item["mirrored_pairs"],
                ),
                (locations, unique, pairs, mirror),
            )
        with self.assertRaisesRegex(ValueError, "overlap or repeated branch"):
            grid.verify_example(self.anchors, [("2x2", [291, 355])] * 2)
        with self.assertRaisesRegex(ValueError, "mirror"):
            grid.verify_example(self.anchors, [("1x1", [417, 480])])

    def test_offline_without_vendor_downloads(self):
        with patch.object(c.sim.panel.s, "CACHE", c.ROOT / "absent"):
            c.assembly((c.ROOT / "assembly.json").read_bytes())

    def test_assembly_match(self):
        m = json.loads((c.ROOT / "assembly.json").read_bytes())
        check.assemble(m["cases"])
        m["cases"][0]["methods"].reverse()
        with self.assertRaisesRegex(ValueError, "identity"):
            check.assemble(m["cases"])


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = c.offline()
        cls.raw = cls.files["routed"]["observed.bin"]

    def test_ripple_and_distribution(self):
        self.assertEqual(check.plus(0xFFFFFFFF, 0, 1), 0)
        self.assertEqual(check.plus(0x7FFFFFFF, 0, 1), 0x80000000)
        self.assertEqual(check.plus(0x33333333, 0x55555555, 0), 0x88888888)
        report = check.validate(self.raw)
        self.assertEqual(sum(m["add"] for m in report.values()), 224)
        self.assertEqual(sum(m["hold"] for m in report.values()), 896)
        self.assertEqual(len({v["observed.bin"] for v in self.files.values()}), 1)
        self.assertEqual(len({v["result.json"] for v in self.files.values()}), 3)

    def test_data_and_repeats(self):
        with self.assertRaisesRegex(ValueError, "byte count"):
            check.validate(self.raw[:-1])
        with self.assertRaisesRegex(ValueError, "unstable"):
            check.validate(self.raw[:-1] + bytes([self.raw[-1] ^ 1]))
        for key, why in (
            (0, "lane 0"),
            (7, "lane 1"),
            (8, "absent"),
            (16, "operand"),
            (20, "carry"),
            (21, "settings"),
            (22, "taps"),
            (24, "token|capture"),
            (25, "count"),
            (26, "status"),
        ):
            data = bytearray(self.raw)
            for offset in (key, key + 27):
                data[offset] ^= 1
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, why):
                check.validate(bytes(data))

    def test_changed_high_lane(self):
        reply = bytearray(self.raw[-86:])
        reply[31] ^= 128
        reply[74] ^= 128
        with self.assertRaisesRegex(ValueError, "lane 7"):
            check.replay_one(reply, 7, 47)

    def test_fatal_cast_as_pass(self):
        for n in range(5):
            bad = {**self.files["cells"], f"fault-{n}.log": b"FATAL: missing file\n"}
            with (
                self.subTest(n=n),
                self.assertRaisesRegex(
                    ValueError, "incomplete transcript|intended reason"
                ),
            ):
                c.validate("cells", bad)
        with self.assertRaisesRegex(ValueError, "receipt"):
            c.validate("cells", self.files["ideal"])

    def test_relabel_and_missing_file(self):
        raw = self.files["routed"]
        receipt = {**json.loads(raw["result.json"]), "physical": True}
        with self.assertRaisesRegex(ValueError, "receipt"):
            c.validate(
                "routed", {**raw, "result.json": formatted(receipt)}, archived=False
            )
        bad = {**raw}
        del bad["fault-4.log"]
        with self.assertRaisesRegex(ValueError, "missing"):
            c.validate("routed", bad)

    def test_recovery(self):
        data = {
            k: base64.b64encode(v).decode() if k == "observed.bin" else v.decode()
            for k, v in self.files["routed"].items()
        }
        encoded = base64.b64encode(zlib.compress(formatted(data), 9)).decode()

        def notice(title, message):
            return {"title": title, "annotation_level": "notice", "message": message}

        segments = [
            notice(f"Carrier560 {i + 1} of 3", encoded[i * 2500 : (i + 1) * 2500])
            for i in range(3)
        ]
        segments.append(
            notice(
                "Expanded digital positions",
                json.dumps(
                    {
                        "assigned": False,
                        "checks": 11200,
                        "configuration": c.sim.panel.s.CARRIER,
                        "decision": "HOLD",
                        "mirrors": [49100, 1083640],
                        "physical": False,
                    }
                ),
            )
        )
        self.assertEqual(c.unpack(segments[::-1]), self.files["routed"])
        for bad in (segments[1:], segments + [segments[1]], segments[:-1]):
            with self.assertRaises(ValueError):
                c.unpack(bad)

    def test_different_job(self):
        task = {
            "id": c.JOBS["ideal"][0],
            "name": "expanded (ideal)",
            "head_sha": c.REV,
            "status": "completed",
            "conclusion": "failure",
            "run_id": c.RUN,
        }
        with self.assertRaisesRegex(ValueError, "different simulation job"):
            c.check_job({"jobs": [task]}, "ideal")
