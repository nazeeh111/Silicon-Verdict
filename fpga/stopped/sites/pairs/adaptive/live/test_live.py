"""Adversarial and integration checks on real digital pin simulator returns."""

import base64
import json
import unittest
import zlib
from collections import Counter
from hashlib import sha256

from ... import simulate
from .. import controller
from . import check, engine, packet, run, score


class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = controller.Library()
        raw = (run.HERE / "pilot.json").read_bytes()
        if (
            sha256(raw).hexdigest()
            != "29f745d70457fc0a7fbdff5ccd8de789bc3be5ee2408353aed12fd72a6769b73"
        ):
            raise ValueError("pilot records changed")
        cls.doc = json.loads(raw)
        rows = {k: v for part in range(3) for k, v in check.sequences("four", part)}
        cls.items = []
        for saved in cls.doc["cases"]:
            burst = zlib.decompress(base64.b64decode(saved["wire"], validate=True))
            if sha256(burst).hexdigest() != saved["raw"]:
                raise ValueError("pilot identity")
            text = ("\n".join(saved["log"]) + "\n").encode("ascii")
            cls.items.append((rows[saved["path"]], burst, text))

    def test_pins(self):
        totals = Counter()
        for values, pred in zip(self.items, self.doc["cases"], strict=True):
            counts = score.path(self.lib, "four", *values)
            self.assertEqual(counts, pred["report"])
            totals.update(counts)
        self.assertEqual(totals["ten_match"], 11)
        self.assertEqual(totals["class_match"], 4)
        self.assertEqual(totals["reject_preflight"], 3)
        self.assertEqual(totals["control_reject"], 2)
        self.assertEqual(totals["unique_label"], 0)

    def test_first_stop_against_driver(self):
        from . import drivers

        reader = drivers.Direct("four")
        paths = [reader.path(lines, burst) for lines, burst, _ in self.items]
        self.assertEqual([p["class_size"] for p in paths], [13, 13, 2, 72])
        self.assertEqual([p["strict_reject"] for p in paths], [0, 0, 1, 1])
        self.assertEqual(
            [p["first_reason"] for p in paths],
            ["clean", "clean", "arithmetic_mismatch", "control_reject"],
        )
        census = drivers.summarize(paths)
        self.assertEqual(
            (
                census["transactions"],
                census["rejected_paths"],
                census["probes_through_first_rejection"],
                census["probes_after_first_rejection"],
            ),
            (11, 2, 10, 1),
        )
        # The controller did not see this first answer. The wire checks
        # must still fail on a damaged frame or inaccurate prediction.
        lines, burst, _ = self.items[-1]
        self.assertEqual(lines[0]["erasure"], "1")
        broken = bytearray(burst)
        broken[295] ^= 4
        with self.assertRaisesRegex(ValueError, "CRC"):
            reader.path(lines, bytes(broken))
        wrong = bytearray.fromhex(lines[0]["ten_bytes"])
        wrong[0] ^= 1
        with self.assertRaisesRegex(ValueError, "unexpected arithmetic"):
            reader.path([{**lines[0], "ten_bytes": wrong.hex()}, *lines[1:]], burst)
        with self.assertRaisesRegex(ValueError, "incomplete class"):
            reader.path(lines[:1], burst[:296])

    def test_live_policy(self):
        for lines, burst, _ in self.items:
            agent = engine.questions(self.lib, lines[0]["policy"])
            x = next(agent)
            for i, r in enumerate(lines):
                self.assertEqual(int(r["input"]), x)
                payload = burst[(i + 1) * 296 - 17 : (i + 1) * 296 - 1]
                reply = None if int(r["erasure"]) == i + 1 else payload[6:14]
                if i + 1 == len(lines):
                    with self.assertRaises(StopIteration):
                        agent.send(reply)
                else:
                    x = agent.send(reply)

    def test_blind(self):
        healthy = engine.questions(self.lib, "healthy")
        self.assertEqual(next(healthy), 79)
        self.assertEqual(healthy.send(None), 207)
        with self.assertRaisesRegex(ValueError, "second erasure"):
            healthy.send(None)
        absent = engine.questions(self.lib, "joint")
        self.assertEqual(next(absent), 79)
        with self.assertRaisesRegex(ValueError, "unsupported"):
            absent.send(bytes(range(8)))

    def test_corrupted_frames_and_logs(self):
        lines, burst, text = self.items[1]
        for pos in (0, 19, 295, len(burst) - 1):
            altered = bytearray(burst)
            altered[pos] ^= 64
            with self.assertRaisesRegex(ValueError, "CRC"):
                score.path(self.lib, "four", lines, bytes(altered), text)
        for altered in (
            text[:-1],
            text + text,
            text.replace(b"CAUGHT 17", b"CAUGHT 16"),
            text.replace(b"START 0", b"START 1"),
        ):
            with self.assertRaises(ValueError):
                score.path(self.lib, "four", lines, burst, altered)
        with self.assertRaises(ValueError):
            score.path(self.lib, "exchange4", lines, burst, text)

    def test_ignored_forecast_tampering(self):
        lines, burst, text = self.items[1]
        self.assertEqual(lines[0]["erasure"], "1")
        fake = [{**lines[0], "ten_bytes": "ff" * 10}, *lines[1:]]
        with self.assertRaisesRegex(ValueError, "projection mismatch"):
            score.path(self.lib, "four", fake, burst, text)

    def test_panel_identity(self):
        source = engine.sources("four")
        self.assertEqual(simulate.hashes(source), self.doc["files"])
        self.assertEqual(len({j for p in range(3) for j, a, b in run.labels(p)}), 862)
        tb = source["pins_tb.sv"]
        self.assertNotIn(b"$fopen", tb)
        self.assertNotIn(b"transactions=", tb)
        self.assertIn(b"$fgets(incoming,file)", tb)

    def test_incomplete_run(self):
        _, pins, text = self.items[0]
        ends = f"0,0,0,joint,0,{len(pins)},{len(text)},0\n".encode("ascii")
        record = run.proof(
            "four", 0, self.doc["tools"], pins, text, ends, engine.sources("four")
        )
        data = (record, pins, text, ends)
        blob = packet.encode(data)
        self.assertEqual(packet.decode(blob), data)
        with self.assertRaises(ValueError):
            score.verify(*data, lib=self.lib)
        parts = packet.notices(blob)
        self.assertEqual(packet.restore("four", 0, parts[::-1]), blob)
        for bad in (parts[:-1], parts + parts, []):
            with self.assertRaises(ValueError):
                packet.restore("four", 0, bad)
        for bad in (blob[:-2], blob + blob, b"no archive"):
            with self.assertRaises(ValueError):
                packet.decode(bad)
        with self.assertRaises(ValueError):
            packet.restore("four", 2, parts)
