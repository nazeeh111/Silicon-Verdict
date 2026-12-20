"""Exercise the exact stopped-bus contract and independently calculated answers."""

import unittest
from pathlib import Path

from firmware import carrytile as original
from firmware import tile_capture as bus

from . import read


class Sequence(unittest.TestCase):
    def test_driver(self):
        cases = tuple(original.trials())
        self.assertEqual(tuple(bus.BURSTS), read.HISTORIES)
        self.assertEqual(len(cases), 792)
        for i, t in enumerate(cases):
            self.assertEqual(
                read.decode(i),
                (*t.operands(), t.carry, 1 - t.inhibit, t.bypass, t.setting()),
            )
            seq = bus.sequence(t)
            self.assertEqual(len(seq), 124)
            self.assertEqual(seq[:3], (bus.Step(0, True, 0, 0),) * 3)
            self.assertEqual(
                [s.op for s in seq[3:14]],
                [148, 149, 150, 151, 144, 145, 146, 147, 152, 192, 192],
            )
            self.assertEqual(seq[68:70], (bus.Step(1, True, 193, 173),) * 2)
            self.assertEqual(seq[14:68], seq[70:])
            self.assertEqual(
                [s.op for s in seq[14:68]], list(range(27)) + list(range(26, -1, -1))
            )
            self.assertTrue(
                all(not s.edge and s.reset_n and s.data == 0 for s in seq[14:68])
            )
            self.assertTrue(all(s.edge for s in seq[:14]))
            # The original readout was taken after four pulses. Only the count changes.
            want = bytearray(t.expected())
            want[17] = 0
            bank = read.truth(i, "complete")
            self.assertEqual(bytes(bank[j] for j in original.READS), want)
            self.assertEqual(bus.inspect(bank)["status"], 0xD4)

    def test_pulses(self):
        t = next(original.trials())
        for history, edges in zip(read.HISTORIES, (0, 1, 2, 3, 2), strict=True):
            seq = bus.sequence(t, history)
            self.assertEqual(len(seq), 122 + edges)
            self.assertEqual(sum(s.edge for s in seq), 14 + edges)
            self.assertEqual(seq[:68], bus.sequence(t)[:68])
            self.assertEqual(seq[-54:], bus.sequence(t)[-54:])
        self.assertEqual(bus.sequence(t, "interrupted")[69], bus.Step(1, True, 0, 0))
        for wrong in ("", "halt", "short ", 0):
            with self.assertRaises(ValueError):
                bus.sequence(t, wrong)
        with self.assertRaises(ValueError):
            bus.sequence(t._replace(ones=33))
        with self.assertRaises(ValueError):
            read.decode(True)

    def test_source(self):
        expected = "10c8f78c165ba126cdb1d2510fd04f3b1a812aa6a7e4be146a621309930b006b"
        self.assertEqual(read.digest(bus.schedule()), expected)
        self.assertEqual(
            read.digest((Path(__file__).parent / "plan.md").read_bytes()), read.PLAN
        )


def make_record(i, h):
    a, b = read.truth(i, "omitted"), read.truth(i, h)
    return a + a[::-1] + b + b[::-1]


class Faults(unittest.TestCase):
    def test_byte_faults(self):
        for i in (253, 261, 308, 791):
            raw = make_record(i, "complete")
            self.assertEqual(bus.banks(raw), read.checked(raw, i, "complete"))
            # Every single bit in either direction is observable.
            for bit in range(len(raw) * 8):
                bad = bytearray(raw)
                bad[bit // 8] ^= 1 << (bit % 8)
                with self.assertRaises(ValueError):
                    bus.banks(bytes(bad))
                with self.assertRaises(ValueError):
                    read.checked(bytes(bad), i, "complete")
            for bank in (0, 54):
                for offset in range(27):
                    # A stable fault evades the reverse scan. Check against the oracle.
                    bad = bytearray(raw)
                    for delta in (offset, 53 - offset):
                        bad[bank + delta] ^= 1
                    bus.banks(bytes(bad))
                    with self.assertRaises(ValueError):
                        read.checked(bytes(bad), i, "complete")
            for bad in (raw[:-1], raw + raw[:1], raw[::-1]):
                with self.assertRaises(ValueError):
                    read.checked(bad, i, "complete")

    def test_substitution(self):
        for i in (253, 261):
            complete = make_record(i, "complete")
            for h in read.HISTORIES:
                x = make_record(i, h)
                self.assertEqual(x[54:62], complete[54:62])
                if h != "complete":
                    with self.assertRaises(ValueError):
                        read.checked(x, i, "complete")
        raw = b"".join(
            make_record(i, h) for i in range(read.TRIALS) for h in read.HISTORIES
        )
        for bad in (
            raw[108:],
            raw + raw[:108],
            raw[108:216] + raw[:108] + raw[216:],
            raw[:108] + raw[:108] + raw[216:],
            raw[::-1],
        ):
            with self.assertRaises(ValueError):
                read.analyze(bad)
        # Check the exhaustive search against a second direct projection.
        tests = read.distinguish(
            [{h: read.truth(i, h) for h in read.HISTORIES} for i in (0, 253, 791)]
        )
        self.assertEqual(len(tests["single_failures"]), 27)
        self.assertEqual(tests["working_pairs"], [["19", "1A"]])
        for i in (0, 253, 791):
            banks = [read.truth(i, h) for h in read.HISTORIES]
            self.assertEqual(len({b[25:27] for b in banks}), 5)


if __name__ == "__main__":
    unittest.main()
