"""Exercise transport rejection independently of the slow pin replays."""

import base64
import json
import unittest
import zlib

from .. import protocol
from . import program as p
from . import reader, run


def project(controller, bank):
    data = b"".join(t + a + s + y for t, a, s, y, *_ in p.issue(controller, bank))
    assert len(data) == 10656
    return data


def substitute(raw, index, position, rewrite_crc=True):
    data = bytearray(raw)
    reach = index * 37 + 8
    data[reach + position] ^= 1
    if rewrite_crc:
        data[reach + 28] = reader.parity(data[reach : reach + 28])
    return bytes(data)


class Pins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpora = {(a, b): project(a, b) for a in p.MODES for b in p.MODES}

    def test_infer_without_echo(self):
        for (declared, bank), blob in self.corpora.items():
            states = reader.transport(blob, declared)
            self.assertEqual(reader.infer(states), reader.ASSIGNMENT[bank])
            for i in range(144):
                if i < 16 or i % 16 != 15:
                    states[i] = b"\xff" * 16
                else:
                    states[i] = bytes(6) + states[i][6:14] + bytes(2)
            self.assertEqual(reader.infer(states), reader.ASSIGNMENT[bank])

    def test_crossed(self):
        for (a, b), data in self.corpora.items():
            o, stream = reader.analyze(data, a)
            self.assertEqual(o["effective"], b)
            self.assertEqual(o["assignment_agrees"], a == b)
            self.assertEqual(o["first_difference"], None if a == b else 136)
            self.assertEqual(o["changed_payload_bytes"], 0 if a == b else 128)
            reader.compare_scans(stream, p.reader.replies(b))
            with self.assertRaises(ValueError):
                reader.compare_scans(stream, p.reader.replies(p.pairing(b, "crossed")))

    def test_either_scan_damaged(self):
        data = self.corpora["four", "four"]
        _, actual = reader.analyze(data, "four")
        for offset in (7, 23, 2303, 2287):
            bad = bytearray(p.reader.replies("four"))
            bad[offset] ^= 1
            with self.assertRaises(ValueError):
                reader.compare_scans(actual, bytes(bad))

    def test_changed_controller_label(self):
        for (a, _), data in self.corpora.items():
            with self.assertRaisesRegex(ValueError, "request 1"):
                reader.analyze(data, p.pairing(a, "crossed"))

    def test_incomplete_or_reordered(self):
        data = self.corpora["four", "four"]
        for changed in (
            data[:-1],
            data[:-37],
            data[37:] + data[:37],
            data + b"\0",
            data[:37] + data[:37] + data[74:],
            data[74:] + data[:74],
        ):
            with self.assertRaises(ValueError):
                reader.analyze(changed, "four")

    def test_recomputed_checksums(self):
        data = self.corpora["exchange4", "exchange4"]
        for field in range(28):
            for frame in (0, 1, 3, 5, 7, 135, 159, 255, 287):
                with (
                    self.subTest(field=field, frame=frame),
                    self.assertRaises(ValueError),
                ):
                    reader.analyze(substitute(data, frame, field), "exchange4")
        with self.assertRaisesRegex(ValueError, "response 136"):
            reader.analyze(substitute(data, 135, 20, False), "exchange4")

    def test_restart(self):
        data = self.corpora["four", "four"]
        # Inject a clean power-on phase, count and stamp in a later ack.
        synthetic = bytearray(data)
        first = 40 * 37 + 8
        synthetic[first + 7 : first + 12] = data[15:20]
        synthetic[first + 28] = reader.parity(synthetic[first : first + 28])
        with self.assertRaisesRegex(ValueError, "edge witnesses"):
            reader.analyze(bytes(synthetic), "four")

    def test_crc(self):
        self.assertEqual(reader.parity(b"123456789"), 244)
        for x in range(256):
            self.assertEqual(reader.parity(bytes([x])), protocol.crc8(bytes([x])))

    def test_public_envelope(self):
        for (a, b), data in self.corpora.items():
            receipt = {
                "case": a + ("-source" if a == b else "-crossed"),
                "uart": p.digest(data),
            }
            notes = list(run.notices(receipt, data))
            self.assertEqual(len(notes), 3)
            self.assertTrue(all(len(n) < 4096 for n in notes))
            saved, *parts = [json.loads(n.split("::")[-1]) for n in notes]
            self.assertEqual(saved, receipt)
            self.assertEqual([x["part"] for x in parts], [0, 1])
            packet = base64.b64decode("".join(x["text"] for x in parts), validate=True)
            self.assertEqual(zlib.decompress(packet), data)
            with self.assertRaises(ValueError):
                list(run.notices({**receipt, "extra": "a" * 4096}, data))

    def test_unfinished_simulation(self):
        for s in (
            "",
            "\n".join(run.PULSE),
            "FRAME 00 01\n" * 288 + "\n".join(run.PULSE),
        ):
            with self.assertRaises(ValueError):
                run.parse(s)
        with self.assertRaises(ValueError):
            p.fixture(b"if(total!=9)")

    def test_nominal_preparation(self):
        for mode in p.MODES:
            src, image = p.assets(mode)
            self.assertGreater(len(image), 100000)
            fixture = p.fixture(src["pins_tb.sv"])
            self.assertTrue(b"if(total!=144)" in fixture)
            self.assertEqual(len(p.stimulus(mode, mode).splitlines()), 144)


if __name__ == "__main__":
    unittest.main()
