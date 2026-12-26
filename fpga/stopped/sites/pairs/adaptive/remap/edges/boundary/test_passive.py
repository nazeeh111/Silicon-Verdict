"""Replay the active probe schedule using actual published paths."""

import re
import unittest

from . import images as im
from . import passive


def expected(mode):
    pulses = []
    for pkt, script, _ in passive.drive.program_for(mode):
        a, q, n, mask, slot, value = passive.drive.driver.p.fw.decode(mode, pkt)
        if (mask, slot, value) != (15, 255, 0) or len(script.splitlines()) != 4:
            raise AssertionError("bad control")
        for _ in range(n):
            pulses.append((len(pulses), q))
            q = (a + 4 * a + 16 * a + q + 8 * q + 16 * q) & 255
    return pulses


class Guard(unittest.TestCase):
    def test_span(self):
        mode, files = passive.source("original")
        lines = files["pins_tb.sv"].decode("ascii")
        hits = re.findall(
            r"if\(pulses==(\d+) && observed_state!==\{8\{8'd(\d+)\}\}\)", lines
        )
        actual = [(int(a), int(b)) for a, b in hits]
        self.assertEqual(len(hits), 18)
        self.assertEqual(actual[:3], [(0, 53), (1, 53), (2, 41)])
        self.assertEqual(actual, expected(mode))

    def test_report(self):
        depths = [1, 3, 6, 7, 9, 12, 13, 15, 18]
        clocks = [3, 5, 12, 14, 18, 27, 28, 33, 37]
        for name in im.NAMES:
            mode = im.drive.image_spec(name)[0]
            raw = im.published(name)[1][: 9 * 296]
            rows = [b"START 0 0"]
            for j, offset in enumerate(range(0, len(raw), 37)):
                a, b = raw[offset : offset + 8], raw[offset + 8 : offset + 37]
                rows.append(f"FRAME {a.hex()} {b.hex()}".encode())
                if j % 8 == 6:
                    i = j // 8
                    start = clocks[i - 1] if i else 0
                    for tick in range(start, clocks[i]):
                        rows.append(f"HELD {i + 1} {tick} {a[4]:02x}".encode())
                    rows.append(f"FLUSH {i + 1} {clocks[i]} {a[4]:02x}".encode())
                    rows.append(f"ISOLATION {i + 1} {depths[i]} {clocks[i]}".encode())
            rows.extend(
                [
                    b"CAUGHT 17 reset edges",
                    b"PASS 36 bursts, 72 frames, idle fault and reset",
                ]
            )
            transcript = b"\n".join(rows)
            actual = passive.verify(mode, name, transcript)
            self.assertEqual((actual["clocks"], actual["operand_reads"]), (37, 46))
            for tag in (b"HELD 1 1 0c", b"FLUSH 1 3 0c"):
                with self.assertRaisesRegex(ValueError, "operand"):
                    passive.verify(mode, name, transcript.replace(tag, tag[:-1] + b"d"))
            with self.assertRaises(ValueError):
                passive.verify(mode, name, transcript.replace(b"2 3 5", b"2 2 5", 1))
            with self.assertRaises(ValueError):
                passive.verify(mode, name, transcript.replace(b"ISOLATION 9", b"X 9"))
