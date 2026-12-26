"""Known corruptions and a second reading of the expanded scans."""

import json
import unittest
import zlib
from collections import Counter
from copy import deepcopy

from . import archive, design, full_report, sweep
from . import full_archive as full


class Observations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.group = "transfer"
        cls.mode = "carrybase"
        cls.records = full.read(cls.group)
        cls.base = archive.read(cls.group)
        cls.program = sweep.stimulus()
        cls.doc, cls.clean, cls.raw = full.check(
            cls.group, cls.mode, cls.records, cls.base, cls.program
        )
        cls.old = cls.base[cls.mode + "-faults.bin"]
        cls.table = design.load()
        cls.masks = cls.program["masks.hex"].splitlines()

    def inspect(self, raw=None, masks=None, old=None):
        return full_report.inspect(
            self.clean,
            self.raw if raw is None else raw,
            self.old if old is None else old,
            self.masks if masks is None else masks,
            self.table,
        )

    def test_coverage(self):
        actual, counts = self.inspect()
        # Independent formula for a visible retention on the first arm.
        # Read the output words from the ordinary captures only.
        expected = {}
        for i in range(1, 792, 2):
            size = min(32, (i // 8) % 33 + 1) if i % 4 == 1 else 32
            for lane in range(2):
                start = i * 108 + lane * 4
                changed = int.from_bytes(
                    self.clean[start : start + 4], "little"
                ) ^ int.from_bytes(self.clean[start + 54 : start + 58], "little")
                for bit in range(size):
                    first = bool(changed >> bit & 1)
                    expected[i, lane, bit] = [first, not first]
        self.assertEqual(actual, expected)
        self.assertEqual(counts["sum_injected"], 13440)
        self.assertEqual(counts["copy_injected"], 25344)
        self.assertEqual(counts["visible"], 19392)
        self.assertEqual(counts["held"], 792)
        self.assertEqual(len(self.old), 622080)
        self.assertEqual(len(self.raw), 4188672)
        rows, parent = full_report.nominations()
        prior = parent["groups"][self.group]["layouts"][self.mode]["coverage"]
        full_report.join(self.group, self.mode, rows, actual, self.table, prior)
        row = next(
            x
            for x in rows
            if x["mode"] == self.mode
            and x["group"] == self.group
            and x["not_in_frozen_mask"]
        )
        row["not_in_frozen_mask"] = ""
        with self.assertRaisesRegex(ValueError, "prior selection"):
            full_report.join(self.group, self.mode, rows, actual, self.table, prior)

    def test_bytes(self):
        for offset in [0, 27, 54, 81, len(self.raw) - 1]:
            buf = bytearray(self.raw)
            buf[offset] ^= 1
            with self.assertRaisesRegex(ValueError, "retention|release"):
                self.inspect(raw=bytes(buf))
        bad = list(self.masks)
        bad[1] = b"00000000"
        with self.assertRaisesRegex(ValueError, "active bits"):
            self.inspect(masks=bad)
        with self.assertRaisesRegex(ValueError, "subset"):
            self.inspect(old=self.old[::-1])

    def test_evidence(self):
        doc = deepcopy(self.doc)
        for name in ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v"):
            observer = deepcopy(doc["observer"])
            observer["sha256"][name] = "0" * 64
            with self.assertRaisesRegex(ValueError, "cell models"):
                archive.cell_inputs(observer)
        for key, value in [
            ("physical", True),
            ("instances", list(reversed(doc["instances"]))),
            ("mode", "carryflipbase"),
        ]:
            changed = dict(self.records)
            changed[self.mode + "-full.json"] = archive.formatted({**doc, key: value})
            with self.assertRaisesRegex(ValueError, "wrong layout"):
                full.check(self.group, self.mode, changed, self.base, self.program)

    def test_repeated_nominations(self):
        raw = zlib.decompress((archive.DIR / "maxima.csv.z").read_bytes()).decode(
            "ascii"
        )
        distinct = set()
        counts = Counter()
        for line in raw.splitlines()[1:]:
            group, _, _, f, c, k, _, _, _, missing = line.split(",")
            for j in missing.split():
                distinct.add((f, c, k, j))
                counts[group] += 1
        summary = json.loads((full.DIR / "results.json").read_bytes())
        transfer = summary["groups"]["transfer"]
        self.assertEqual(counts, {"transfer": 174})
        self.assertEqual(len(distinct), 57)
        self.assertEqual(transfer["additional_distinct"], len(distinct))
        self.assertEqual(transfer["totals"]["formerly_missing"], counts["transfer"])
        self.assertEqual(summary["totals"]["injections"], 8 * 38784)
        self.assertEqual(summary["totals"]["visible"], 8 * 19392)


if __name__ == "__main__":
    unittest.main()
