"""Read the immutable E replay as a lab would, independently of the plan generator."""

import hashlib
import json
import unittest
import zlib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "records/selector"
ORIGINAL = "carrytile-matched"
EXCHANGE = "carryfliptile-matched"
SEAL = "eba03b339dbf8f3af6a566aaa7b32597c1596b8d68a3f0ddb97c3f815d8d8979"


def check(ok, label):
    if not ok:
        raise ValueError(label)


def decode(packet, swap):
    """Use the two returned banks alone. A different test checks the command stream."""
    check(len(packet) == 108, "reply count")
    pre, post = packet[:27], packet[54:81]
    check(pre[::-1] == packet[27:54] and post[::-1] == packet[81:], "scan directions")
    c = pre[20] - 164
    m = pre[21]
    check(c in (0, 1) and (m & 15 == 15 or m in (129, 130)), "control setting")
    q = int.from_bytes(pre[:4], "little")
    a = int.from_bytes(pre[16:20], "little")
    check(
        pre[:4] == pre[4:8]
        and pre[8:16] == bytes(8)
        and pre[22:] == bytes(4) + b"\xe1",
        "initial state",
    )
    t = c if m & 64 else 1 - c
    check(
        post[8:20] == pre[8:20]
        and post[20:] == bytes([164 + 2 * c + t, m, 255 * t, 255 * t, 173, 0, 228]),
        "final state",
    )
    for j in (0, 1):
        want = (a + q + t) % (1 << 32)
        if m & 128:
            want = ((t ^ (m >> (4 + j))) & 1) * 0xFFFFFFFF
        if not (m & (1 << (j ^ swap))):
            want = q
        check(
            int.from_bytes(post[4 * j : 4 * j + 4], "little") == want, "incorrect lane"
        )
    return a, q, c, m


def framing(raw, swap):
    check(len(raw) == 129600, "frame size")
    counts = Counter()
    for n in range(3):
        frames = [
            decode(raw[i : i + 108], swap)
            for i in range(n * 43200, (n + 1) * 43200, 108)
        ]
        check(
            frames[:4]
            == [(0, 0, 1, 159), (0, 0, 1, 175), (0, 0, 0, 129), (0, 0, 0, 130)],
            "identity sequence",
        )
        cases = Counter((a, q, c) for a, q, c, m in frames[4:])
        for j in range(64):
            s = hashlib.sha256(("sv-visible-reference-v1/" + str(j)).encode()).digest()
            x = int.from_bytes(s[:4], "big"), int.from_bytes(s[4:8], "big"), s[8] & 1
            check(cases[x] >= 6, "missing reference")
            cases[x] -= 6
        check(sum(cases.values()) == 12, "extra trials")
        counts.update(frames)
    return counts


class Recorded(unittest.TestCase):
    def test_pinned_original_bytes(self):
        files = sorted(str(f.relative_to(ROOT)) for f in ROOT.rglob("*") if f.is_file())
        self.assertEqual(len(files), 8)
        identity = hashlib.sha256()
        for p in files:
            identity.update(
                p.encode() + b"\0" + hashlib.sha256((ROOT / p).read_bytes()).digest()
            )
        self.assertEqual(identity.hexdigest(), SEAL)

    def test_raw_words_and_unfiltered_inputs(self):
        for swap, mode in enumerate((ORIGINAL, EXCHANGE)):
            prior = None
            for phase in ("rtl", "mapped"):
                doc = json.loads((ROOT / mode / (phase + ".json")).read_bytes())
                raw = zlib.decompress((ROOT / mode / (phase + ".bin.z")).read_bytes())
                self.assertEqual((doc["layout"], doc["phase"]), (mode, phase))
                self.assertEqual((doc["shots"], doc["reply_bytes"]), (1200, len(raw)))
                self.assertEqual(hashlib.sha256(raw).hexdigest(), doc["reply_sha256"])
                self.assertFalse(doc["physical"] or doc["approved"])
                self.assertEqual(doc["decision"], "HOLD")
                observed = framing(raw, swap)
                self.assertEqual(len(observed), 310)
                self.assertEqual(len(observed), doc["distinct_programs"])
                if prior is not None:
                    self.assertEqual(raw, prior)
                prior = raw

    def test_wrong_lane_and_consistent_corruption(self):
        raw = zlib.decompress((ROOT / ORIGINAL / "rtl.bin.z").read_bytes())
        shot = bytearray(raw[216:324])
        decode(shot, 0)
        with self.assertRaisesRegex(ValueError, "incorrect lane"):
            decode(shot, 1)
        shot[54] ^= 1
        with self.assertRaisesRegex(ValueError, "scan directions"):
            decode(shot, 0)
        shot[107] ^= 1
        with self.assertRaisesRegex(ValueError, "incorrect lane"):
            decode(shot, 0)


if __name__ == "__main__":
    unittest.main()
