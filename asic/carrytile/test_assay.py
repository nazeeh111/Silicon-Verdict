"""Check the complete public bus stream without requesting a layout archive."""

import unittest

from asic.carryspan import path

from . import assay, packets, stage


class TwoLane(unittest.TestCase):
    def test_all_banks(self):
        count = 0
        edges = 0
        for layout in stage.MODES:
            case = packets.load(layout)
            raw, expected = assay.pattern(case)
            for line, reply, op in zip(
                raw.splitlines(), expected, case["transactions"], strict=True
            ):
                number, size, data, answer = line.decode().split()
                idx = int(number)
                self.assertEqual(reply, [idx, answer])
                self.assertEqual((idx, data), (op["index"], op["bytes"]))
                self.assertEqual(int(size) * 4, len(data))
                self.assertEqual(int(size) + 22, op["edges"])
                words = bytes.fromhex(answer)
                self.assertEqual(len(words), 19)
                self.assertEqual(words[8:12], bytes.fromhex("719eac35"))
                self.assertEqual(words[-3:], bytes([(idx % 256) ^ 193, 2, 212]))
                self.assertEqual(words[12], 165 + (op["sign"] == "fall"))
                self.assertEqual(words[13], 143 if op["bypass"] else 15)
                carry = 255 if op["sign"] == "rise" else 0
                self.assertEqual(words[14:16], bytes([carry, carry]))
                if op["bypass"]:
                    self.assertEqual(words[:8], bytes([carry]) * 8)
                count += 1
                edges += op["edges"]
        self.assertEqual((count, edges), (1010, 38486))

    def test_leading_zero_and_changed_trailer(self):
        case = packets.load("carrytile")
        op = case["transactions"][0]
        command = op["bytes"]
        for x in ("00" + command, command[:-2] + "00", command[:-4]):
            op["bytes"] = x
            with self.assertRaises(ValueError):
                assay.pattern(case)

    def test_controller_indices(self):
        for w in (64, 128, 256):
            lookup = [path.canonical(j, w) for j in range(w + 78)]
            self.assertEqual(lookup, list(range(w)) + list(range(256, 334)))
            with self.assertRaises(ValueError):
                path.canonical(w + 78, w)
        with self.assertRaises(ValueError):
            path.canonical(2, 32)
