"""Corrupt an actual first pin transaction and check the independent reader."""

import unittest

from ..check import crc, sha
from . import wire, wire_check, wire_delivery, wire_report


class Witness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = (wire_check.BASE / "wire-first.txt").read_bytes()
        cls.rows = wire.groups("four")[1]
        cls.row = cls.rows[0]
        cls.raw = wire.read(cls.log, cls.rows)

    def test_first_digital_witness(self):
        self.assertEqual(
            sha(self.log),
            "5ef2f39013d6a7c9a86a4ff5d54d66a282c26a50a08ed051c3daa9afba4e6fce",
        )
        self.assertEqual(
            sha(self.raw),
            "f3ff64864fa5e8e189b71b1a364055d9d35bcdb5b9441573b4b1e341b51677c4",
        )
        after, reading = wire_report.driver_step("four", self.row, self.raw, (0, 0, 0))
        self.assertEqual(after, (15, 7, 1))
        self.assertEqual(reading, wire_check.inspect("four", self.row, self.raw))
        self.assertTrue(reading["unanimous_wrong"])
        self.assertTrue(reading["ten_match"])
        self.assertTrue(reading["reject_preflight"])
        self.assertTrue(reading["agreement_rule_miss"])
        self.assertEqual(reading["changes"], list(range(6, 14)))
        self.assertEqual((self.row["a"], self.row["q"]), ("40", "40"))
        self.assertEqual(wire_check.word(40, 40)[6], 48)
        self.assertEqual(bytes.fromhex(reading["observed"])[6:14], bytes([40]) * 8)

    def test_bad_commands_records_and_checksums(self):
        for i in (0, 7, 9, 36, 37, 75, 90, -28, -10, -1):
            x = bytearray(self.raw)
            x[i] ^= 1
            with self.assertRaises(ValueError):
                wire_check.inspect("four", self.row, bytes(x))
        for offset, ix in [(0, 3), (2, 4), (5, 4), (7, 10), (7, 11)]:
            # Corrupt request or reply but recompute its own checksum.
            request = offset < 5
            x = bytearray(self.raw)
            start = 37 * offset + (0 if request else 8)
            stop = start + (8 if request else 29)
            x[start + ix] ^= 1
            x[start:stop] = crc(bytes(x[start : stop - 1]))
            with self.assertRaises(ValueError):
                wire_check.inspect("four", self.row, bytes(x))
        with self.assertRaises(ValueError):
            wire_check.inspect("exchange4", self.row, self.raw)
        with self.assertRaises(ValueError):
            wire_check.inspect("four", {**self.row, "q": "39"}, self.raw)
        with self.assertRaises(ValueError):
            wire_check.score("four", self.raw)

    def test_uncensored_difference(self):
        for i in (5, 7, 15):
            x = bytearray(self.raw)
            x[-17 + i] ^= 1
            x[-29:] = crc(bytes(x[-29:-1]))
            _, r = wire_report.driver_step("four", self.row, bytes(x), (0, 0, 0))
            self.assertEqual(r["ten_match"], i == 15)
            self.assertEqual(
                r["status"], "arithmetic_mismatch" if i == 7 else "control_reject"
            )
            self.assertFalse(r["agreement_rule_miss"])
            self.assertTrue(r["reject_preflight"])
        # An unmodified response to a different prediction is still a discordance.
        r = wire_check.inspect("four", {**self.row, "bytes": "ff" * 10}, self.raw)
        self.assertFalse(r["ten_match"])

    def test_no_pass_for_wrong_injection(self):
        for a, b in [
            (b"CAUGHT 17", b"CAUGHT 16"),
            (b"START 8 13", b"START 8 0"),
            (b"4 bursts", b"5 bursts"),
            (b"FRAME", b"ERR"),
        ]:
            with self.assertRaises(ValueError):
                wire.read(self.log.replace(a, b, 1), self.rows)
        with self.assertRaises(ValueError):
            wire.read(self.log + self.log, self.rows)
        self.assertEqual(
            wire_delivery.rebuild(self.raw, self.rows, wire_delivery.trailer(self.log)),
            self.log,
        )

    def test_identity_and_vector_tags(self):
        groups = wire.groups("four")
        with self.assertRaises(ValueError):
            wire.read(self.log, groups[2])
        self.assertEqual([int(r["tag"]) for r in groups[5]], list(range(128)))
        self.assertEqual(int(groups[6][0]["tag"]), 0)
        self.assertEqual(
            [int(r["q"]) for batch in (5, 6) for r in groups[batch]], list(range(256))
        )
        self.assertEqual(
            {(r["first"], r["second"]) for b in (5, 6) for r in groups[b]},
            {("8", "36")},
        )
        self.assertEqual(
            {j["arm"] for j in wire_check.population("exchange4")}, set(wire_check.ARMS)
        )

    def test_archive_identity_and_members(self):
        import zipfile
        from io import BytesIO

        from . import wire_restore as saved

        def make(names):
            data = BytesIO()
            with zipfile.ZipFile(data, "w") as z:
                for name in sorted(names):
                    z.writestr("four/" + name, self.log)
            return data.getvalue()

        names = saved.names("four")
        good = make(names)
        self.assertEqual(saved.members("four", good)["01.log"], self.log)
        for changed in (
            names - {"04.json"},
            names | {"extra"},
            names - {"trial.json"} | {"../trial.json"},
        ):
            with self.assertRaises(ValueError):
                saved.members("four", make(changed))
        with self.assertRaises(ValueError):
            saved.audit("four", good)
        with self.assertRaises(ValueError):
            saved.members("exchange4", good)
        for mode in saved.ARCHIVES:
            self.assertEqual(len(saved.names(mode)), 7 + 2 * wire_check.SIZES[mode][0])

    def test_notice_length_and_order(self):
        for mode in ("four", "exchange4"):
            data = self.raw * 142
            notes = wire_delivery.chunks(mode, data)
            self.assertLessEqual(max(map(len, notes)), 4000)
            self.assertEqual(wire_delivery.join(mode, notes[::-1]), data)
            with self.assertRaises(ValueError):
                wire_delivery.join(mode, [s[:3500] for s in notes])
            # A previous job retained only 4096 characters of each long notice.
            old = f"{mode} 0 {sha(data)} " + ("a" * 7000)
            with self.assertRaises(ValueError):
                wire_delivery.join(mode, [old[:4096]])

    def test_column_and_message_integrity(self):
        data = self.raw * 128
        self.assertEqual(
            wire_delivery.inverse(wire_delivery.transpose(data), 128), data
        )
        # Long enough to require two messages without creating a materialized run.
        packed = data[:10856]
        pieces = wire_delivery.chunks("four", packed)
        self.assertGreater(len(pieces), 1)
        self.assertEqual(wire_delivery.join("four", list(reversed(pieces))), packed)
        for mutation in [
            [],
            pieces[:1],
            pieces[1:],
            pieces * 2,
            [pieces[0][:-2], *pieces[1:]],
            [s.replace("four", "exchange4") for s in pieces],
        ]:
            with self.assertRaises(ValueError):
                wire_delivery.join("four", mutation)
        z = wire_delivery.encode(
            self.raw * 1578, {"fixture": True}, [], {"synthetic": True}
        )
        self.assertEqual(wire_delivery.unpack("four", z)[0], self.raw * 1578)
        for invalid in (z[:-3], z + b"excess", z + z, b"bad"):
            with self.assertRaises(ValueError):
                wire_delivery.unpack("four", invalid)
        with self.assertRaises(ValueError):
            wire_delivery.unpack("exchange4", z)


if __name__ == "__main__":
    unittest.main()
