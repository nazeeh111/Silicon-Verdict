"""Independent positive and negative checks for the isolated grid."""

import json
import unittest

from . import fixture, io, sources, timing, truth


class Truth(unittest.TestCase):
    def test_golden(self):
        for flip in (False, True):
            planes = truth.golden(flip)
            for a, b in [(0, 0), (1, 255), (3, 19), (127, 128), (153, 202), (255, 255)]:
                idx = (a + 256 * b) ^ (65535 if flip else 0)
                value = sum(((p >> idx) & 1) << i for i, p in enumerate(planes))
                self.assertEqual(value, a * b)
        broken = list(truth.golden())
        broken[15] ^= 1 << 65409
        with self.assertRaisesRegex(ValueError, "wrong product at 129 . 255 bit 15"):
            truth.compare(broken)

    def test_gates(self):
        m = truth.MASK
        a, b, s = truth.INPUTS[:3]
        self.assertEqual(truth.gate("NOT", a) ^ a, m)
        self.assertEqual(truth.gate("MUX", a, b, s) & s, b & s)
        self.assertEqual(truth.gate("MUX", a, b, s) & ~s, a & ~s)
        self.assertEqual(truth.gate("XNOR", a, b), m ^ a ^ b)
        with self.assertRaises(ValueError):
            truth.gate("LATCH", a)

    def test_metadata(self):
        files = {"abc": "semantic content", "log": "x"}
        blob = io.encode("logic", "arrival", {"trial": 1}, files)
        self.assertEqual(io.decode("logic", "arrival", blob)[1], files)
        with self.assertRaises(ValueError):
            io.decode("logic", "prefix", blob)
        body = json.loads(blob)
        for k, v in (
            ("size", body["size"] - 1),
            ("physical", True),
            ("approved", True),
            ("sha256", "0" * 64),
        ):
            with self.assertRaises(ValueError):
                io.decode("logic", "arrival", sources.dump(dict(body, **{k: v})))

    def test_closure(self):
        corners = {
            k: {
                "period_fs": 20000000,
                "hold_fs": 0,
                "setup": [[0, "bankA0"]] * 16,
                "hold": [[0, "bankB0"]] * 16,
                "signal_annotation": True,
                "missing_checks": False,
                "limit_violations": 0,
            }
            for k in ("tt", "ss", "ff")
        }
        net = {
            "terminals": 4,
            "nodes": 5,
            "resistors": 7,
            "disconnected": [],
            "different_pins": {},
            "sta_exceptions": {},
            "nets": 2,
        }
        case = {
            "proof": True,
            "views": corners,
            "nets": 2,
            "connectivity": net,
            "drc": 0,
            "antenna": 0,
        }
        self.assertEqual(timing.issues(case), [])
        net["disconnected"].append("one")
        corners["ff"]["hold"][15] = [-1, "bankB0"]
        corners["ff"]["hold_fs"] = -1
        corners["ss"]["signal_annotation"] = False
        case["drc"] = 1
        self.assertEqual(
            set(timing.issues(case)), {"drc", "disconnected", "ff-hold", "ss-signal"}
        )
        corners["tt"]["period_fs"] -= 1
        with self.assertRaisesRegex(ValueError, "margins"):
            timing.issues(case)

    def test_inputs(self):
        self.assertEqual(len(set(sources.LABELS)), 22)
        codes = [sources.render({}, k) for k in sources.GROUPS["proposed"]]
        self.assertEqual(len(set(codes)), 3)
        self.assertTrue(all("assign y[15]" in text for text in codes))
        self.assertEqual(fixture.wrapper().count("sg13cmos5l_dfrbpq_1 "), 32)
        self.assertEqual(
            len({line.split()[-1] for line in fixture.PCF.splitlines()}), 33
        )
        self.assertEqual(fixture.logic("booth").count("select -assert-none t:$mul"), 2)
        self.assertNotIn("booth", fixture.logic("direct"))


if __name__ == "__main__":
    unittest.main()
