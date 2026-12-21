"""Negative checks on the independent histogram, coupled tie and both bus sequences."""

import copy
import unittest

from firmware.carrytile import trials

from . import design, drive, verify


class Visibility(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = design.load()

    def test_panel(self):
        table = verify.audit(self.report)
        self.assertEqual(table["assignments_enumerated"], 8191)
        self.assertEqual(table["states_in_histograms"], 94489149439)
        self.assertEqual(table["word_lower_bound"], 6)
        self.assertEqual(table["joint_optima"], 12005000)
        row = self.report["rows"]
        for k in (31, 32):
            choice = row[k]["policies"]["coupled"]
            self.assertEqual(choice["a"], 0x0F0F0F0F)
            self.assertEqual(choice["score"], k - 28)
        self.assertEqual(
            row[31]["policies"]["coupled"]["q"] ^ row[32]["policies"]["coupled"]["q"],
            1 << 31,
        )

    def test_mutants(self):
        for target in ("count", "mask", "cohort", "tie", "score"):
            data = copy.deepcopy(self.report)
            rows = data["rows"]
            if target == "count":
                rows[32]["exchanges_by_score"][4] += 1
            elif target == "mask":
                rows[0]["policies"]["coupled"]["a"] ^= 1
            elif target == "cohort":
                rows.pop()
            elif target == "tie":
                c = rows[31]["policies"]["coupled"]
                # Legal, same distance in this byte, wrong tie resolution.
                c["a"] ^= 0x11
                c["q"] ^= 0x11
            else:
                rows[31]["policies"]["swapped"]["score"] = 4
            with self.subTest(target=target), self.assertRaises(ValueError):
                verify.audit(data)

    def test_buses(self):
        code, raw, commands, want = drive.patterns()
        steps = code.decode().splitlines()
        self.assertEqual(sum(int(t[0]) & 1 for t in steps), 16 * 792)
        for i, (t, line) in enumerate(
            zip(trials(), commands.splitlines(), strict=True)
        ):
            key, n, body, word = line.split()
            req = bytes.fromhex(body.decode())
            self.assertEqual([int(key), int(n)], [i, 15])
            self.assertEqual(req[16:], t.writes()[16:])
            self.assertEqual(req[::2], t.writes()[::2])
            a = int.from_bytes(req[1:8:2], "little")
            q = int.from_bytes(req[9:16:2], "little")
            v = (a + q + (t.carry ^ int(not t.inhibit))) % (1 << 32)
            if t.bypass:
                v = (2**32 - 1) * (t.carry ^ int(not t.inhibit))
            sample = raw[108 * i : 108 * (i + 1)]
            self.assertEqual(sample[:8], q.to_bytes(4, "little") * 2)
            self.assertEqual(sample[54:62], v.to_bytes(4, "little") * 2)
            self.assertEqual(sample[54:62], t.expected()[:8])
            self.assertEqual(sample[16:20], sample[70:74])
            self.assertEqual(sample[70:74], a.to_bytes(4, "little"))
            self.assertEqual(sample[79:81], b"\x00\xd4")
            four = bytes.fromhex(word.decode())
            self.assertEqual(four[-2:], b"\x02\xd4")
            self.assertEqual(four[:17], sample[54:62] + sample[70:79])
            self.assertEqual(want[i], [i, word.decode()])


if __name__ == "__main__":
    unittest.main()
