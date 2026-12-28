"""Read all F controller responses without the software serial codec."""

import json
import unittest
from pathlib import Path
from struct import unpack

from . import readback as r


def checksum(data):
    z = 0
    for b in data:
        z ^= b
        for _ in range(8):
            z = ((z << 1) ^ (7 if z & 128 else 0)) & 255
    return z


class Replay(unittest.TestCase):
    def test_each_recorded_transaction(self):
        root = (
            Path(__file__).resolve().parents[2] / "asic/carrytile/encoded/records/pins"
        )
        for flipped, name in enumerate(r.MODES[:2]):
            replies = json.loads(r.read(r.HERE / name / "frames.json.z", 512000))
            raw = r.read(root / name / "mapped.bin.z", 588384)
            sessions = replies["sessions"]
            self.assertEqual(len(sessions), 2074)
            picks = [0, 1, 2, 3, 4, 5, 1154, 1819, 2073, 2073]
            self.assertEqual(replies["decoded"], [sessions[i] for i in picks])
            self.assertEqual(replies["logic"], replies["decoded"])
            for seq, (tx, rx) in enumerate(sessions):
                command = bytes.fromhex(tx)
                reply = bytes.fromhex(rx)
                self.assertEqual((len(command), len(reply)), (20, 39))
                self.assertEqual((checksum(command), checksum(reply)), (0, 0))
                sync, tag, number, a, u, v, config, control, token = unpack(
                    "<BBHIIIBBB", command[:-1]
                )
                self.assertEqual((sync, tag, number), (165, (249, 252)[flipped], seq))
                self.assertLess(config, 4)
                self.assertEqual(reply[:19], b"\x5a" + command[1:-1])
                x, y, p, carry, setting, taps, echo, overrun, state = unpack(
                    "<IIIBBHBBB", reply[19:38]
                )
                self.assertEqual(
                    (p, setting, echo, overrun, state), (a, control, token, 2, 244)
                )
                launch = config & 1
                now = launch if control & 64 else 1 - launch
                self.assertEqual((carry, taps), (164 + 2 * launch + now, 65535 * now))
                for lane, (word, result) in enumerate(((u, x), (v, y))):
                    active = (control >> (lane ^ flipped)) & 1
                    low = word % 256 if control & (4 << lane) else 255 - word % 256
                    total = a + (word // 256) * 256 + low + now
                    if not active:
                        self.assertEqual(word, result)
                    elif control & 128:
                        self.assertEqual(
                            result, 4294967295 * (((control >> (4 + lane)) & 1) ^ now)
                        )
                    else:
                        self.assertEqual(result, total % 4294967296)
                if 2 <= seq < 1818:
                    off = 324 * (seq - 2)
                    pre = raw[off : off + 27]
                    post = raw[off + 54 : off + 81]
                    self.assertEqual(command[8:16], pre[:8])
                    self.assertEqual(
                        reply[19:38], post[:8] + post[16:25] + b"\2" + post[26:]
                    )
                    self.assertEqual(post[25], 0)
                elif seq >= 1818:
                    self.assertEqual(control, seq - 1818)

    def test_both_routes_pinned(self):
        for name in r.MODES:
            image = r.read(r.HERE / name / "controller.bin.z", 104090)
            self.assertEqual(len(image), 104090)
            self.assertEqual(r.digest(image), r.IMAGES[name])
            with self.assertRaises(ValueError):
                r.read(r.HERE / name / "controller.bin.z", 104089)
        self.assertEqual(len(set(r.IMAGES.values())), 3)


if __name__ == "__main__":
    unittest.main()
