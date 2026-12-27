"""Controls for bit packing, path scoring and simultaneous readback."""

import json
import random
import unittest
from collections import Counter
from pathlib import Path

from . import report
from . import simultaneous_packed as p


class PackedLogic(unittest.TestCase):
    def test_bit_order_and_scalars(self):
        raw = bytes([0, 1, 128, 255, 63, 19, 13, 67, 88])
        cols = p.columns(raw)
        self.assertEqual(
            [
                sum(((w >> i) & 1) << j for j, w in enumerate(cols))
                for i in range(len(raw))
            ],
            list(raw),
        )
        d = p.Packed(len(raw))
        self.assertEqual(d.expand(1), 511)
        self.assertEqual(d.expand(p.Vector(1)), 1)
        self.assertEqual(d.gate("^", 1, p.Vector(1)), 510)

    def test_port_mask(self):
        rng = random.Random(8754)
        words = [rng.randrange(1 << 17) for _ in range(200)]
        # Plant a transition on four link pins and a change on one side pin.
        words[:4] = [0x02, 0x0D, 0x02, 0x4D]
        probes = p.repack([f"{w:05x}" for w in words], 17)
        rule = [0x0F, 0x02, 0xFC0]
        for shift in (0, 2):
            t, s = p.pin_test(probes, [f"{w:x}" for w in rule], shift)
            for i in range(0, len(words) - 3, 4):
                expected = report.pins_between(
                    words[i + shift], words[i + shift + 1], rule
                )
                self.assertEqual(((t >> i) & 1, (s >> i) & 1), expected)
        self.assertEqual(report.pins_between(*words[0:2], rule), (True, True))
        self.assertEqual(report.pins_between(*words[2:4], rule), (True, False))

    def test_scan_mutations(self):
        # No permutation between the physical lanes or the held probe inputs.
        data = bytes([0, 0, 0, 8, 0, 16])

        def normal(name):
            return p.columns(data)[int(name[-2])] if name.startswith("uo_out") else 0

        p.read(normal, data, "planted")

        def wrong(name):
            return normal(name) ^ (4 if name == "uo_out[1]" else 0)

        with self.assertRaisesRegex(ValueError, r"case 2 uo_out\[1\]"):
            p.read(wrong, data, "planted")

    def test_pack_archive(self):
        self.assertEqual(p.pin_bytes([1, 10, 0x8100], 16), bytes([1, 0, 10, 0, 0, 129]))

    def test_report(self):
        doc = json.loads(
            (
                Path(__file__).resolve().parent / "records/simultaneous_logic.json"
            ).read_bytes()
        )
        records = p.verify_record(doc)
        for key in ("physical", "approved", "method", "decision", "operands_sha256"):
            with self.assertRaises(ValueError):
                p.verify_record({**doc, key: "invalid"})
        self.assertEqual(
            set(records),
            {g + "/" + m for g, names in p.routes.GROUPS.items() for m in names},
        )
        totals = Counter()
        summary = Counter()
        for layout in records.values():
            self.assertEqual(layout["reference"]["reference_read_bytes"], 1584 * 108)
            for name, rec in layout["injections"].items():
                self.assertEqual(
                    rec["selected"] + rec.get("miss", 0) + rec.get("absent", 0), 1188
                )
                self.assertLessEqual(rec["distinct_within_menu"], rec["selected"])
                self.assertEqual(
                    108 * rec["selected"], rec["forced_and_released_read_bytes"]
                )
                summary[name] += rec["selected"]
                v = layout["pins"][name]
                self.assertEqual(v["strict_hits"], v["strict"])
                self.assertEqual(v["paired_changes"], 0)
                self.assertEqual(v["side_changes"], 0)
                totals.update(v)
        self.assertEqual(totals["checks"], 5240832)
        self.assertEqual(totals["strict"], 2179942)
        self.assertEqual(summary["original"], 6469)
        self.assertEqual(summary["six"], 8892)
        self.assertEqual(summary["eight"], 9072)
        self.assertEqual(summary["universal"], 9072)


if __name__ == "__main__":
    unittest.main()
