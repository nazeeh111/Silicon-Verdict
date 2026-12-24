"""Check archived response integrity and the meaning of a one-edge stop."""

import json
import unittest

from . import drivers as d


class Historical(unittest.TestCase):
    def test_all_shards(self):
        result = json.loads((d.CAPTURES / "drivers.json").read_text())
        self.assertEqual(set(result["shards"]), set(d.BLOBS))
        raw = frames = labels = 0
        for mode in d.MODES:
            programs = set()
            for j in range(3):
                name = f"{mode}-{j}.xz"
                record = result["shards"][name]
                data = (d.CAPTURES / name).read_bytes()
                self.assertEqual(
                    (d.sha(data), d.JOBS[mode][j]), (record["xz"], record["job"])
                )
                self.assertEqual(d.sha(data), d.BLOBS[name])
                manifest, wire, log, ends = d.packet.decode(data)
                self.assertEqual(manifest, record["record"])
                self.assertEqual(
                    (d.sha(wire), d.sha(log), d.sha(ends)),
                    tuple(manifest[k] for k in ("pins", "log", "boundaries")),
                )
                programs.add(manifest["tools"]["compiled_test"])
                raw += len(wire)
                frames += manifest["frames"]
                labels += manifest["cases"]
            self.assertEqual(len(programs), 1)
        self.assertEqual((raw, frames, labels), (8929728, 241344, 1724))

    def test_corrupted_or_swapped(self):
        blob = (d.CAPTURES / "four-0.xz").read_bytes()
        for bad in (blob[:14], blob[:-1], blob + blob):
            with self.assertRaises(ValueError):
                d.packet.decode(bad)
        with self.assertRaisesRegex(ValueError, "swapped panel"):
            d.panel(d.Direct("exchange4"), 0, blob, None)
        rec, pins, log, ends = d.packet.decode(blob)
        damaged = d.packet.encode((rec, pins[:-1] + bytes([pins[-1] ^ 4]), log, ends))
        with self.assertRaisesRegex(ValueError, "historical job"):
            d.panel(d.Direct("four"), 0, damaged, None)

    def test_control_exception(self):
        paths = d.check.sequences("four", 586 % 3)
        _, wire, _, _ = d.packet.decode((d.CAPTURES / "four-1.xz").read_bytes())
        start = 0
        for number, lines in paths:
            stop = start + 296 * len(lines)
            if number == 3342:
                found = d.Direct("four").path(lines, wire[start:stop])
                self.assertEqual(
                    (
                        found["first"],
                        found["second"],
                        found["healthy_class"],
                        found["first_reason"],
                    ),
                    (17, 41, 1, "control_reject"),
                )
                return
            start = stop
        self.fail("missing control example")
