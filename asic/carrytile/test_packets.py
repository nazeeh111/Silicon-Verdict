"""Test certificates on exhaustive small matrices and on real path directions."""

import copy
import itertools
import json
import unittest

from manufacturing.records import formatted

from . import audit, packets
from . import packet_check as chk


class Assignment(unittest.TestCase):
    def test_all_binary_three(self):
        for flat in itertools.product((0, 1), repeat=9):
            m = [flat[i : i + 3] for i in (0, 3, 6)]
            best = min(
                sum(m[i][p] for i, p in enumerate(o))
                for o in itertools.permutations(range(3))
            )
            cert = packets.assign(m)
            self.assertEqual(sum(cert["u"]) + sum(cert["v"]), best)
            self.assertEqual(chk.minimum(m), best)

    def test_free_completion(self):
        for k in range(1, 33):
            for j in range(1, 33):
                for s, t in itertools.product((0, 1), repeat=2):
                    a = (k, (1 << (k - s)) - 1)
                    b = (j, (1 << (j - t)) - 1)
                    want = chk.mismatch(f"{a[1]:0{k}b}"[::-1], f"{b[1]:0{j}b}"[::-1])
                    cost, q = packets.compatible_bytes(a, b)
                    self.assertEqual(cost, want)
                    for p, v in zip((a, b), q, strict=True):
                        self.assertEqual((v ^ chk.A) % (1 << p[0]), p[1])

    def test_real_bank(self):
        sample = audit.summaries("carrytile")[0]["carrytile"]
        data = json.loads(formatted(packets.make("carrytile", sample)))
        chk.verify(data, sample)
        for kind in ("dual", "byte", "absent", "order", "wrong clocks", "direction"):
            x = copy.deepcopy(data)
            case = x["signs"]["rise"]
            op = x["transactions"][0]
            if kind == "dual":
                case["assignment_certificate"]["u"][0] += 1
            if kind == "order":
                x["transactions"].reverse()
            if kind == "direction":
                case["classes"]["ff"][0][1] ^= 1
            if kind == "wrong clocks":
                op["edges"] += 1
            if kind == "byte":
                op["bytes"] = op["bytes"][:-2] + "11"
            if kind == "absent":
                op["bytes"] = op["bytes"][:16] + "88" + op["bytes"][18:]
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                chk.verify(x, sample)
