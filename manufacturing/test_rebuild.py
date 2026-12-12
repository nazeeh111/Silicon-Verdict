"""Negative controls for independent rerun comparisons."""
import unittest
from .records import norm, normalize_gds, from_zip, formatted, unpack, check
from .kit import archive


class RebuildTest(unittest.TestCase):
    def test_normalization_is_narrow(self):
        key = b'"timing__setup_r2r__ws":Infinity'
        obj = b'{' + key + b',"global_route__fastroute__initial_rsmt_s":0.03}'
        n = lambda body: norm("final/metrics.json", body)
        self.assertEqual(n(obj), n(obj.replace(b"0.03", b"0.05")))
        for val in [b'"Infinity"', b'2.5', b'null', b'-Infinity']:
            self.assertNotEqual(n(obj), n(obj.replace(b"Infinity", val)))
        self.assertNotEqual(n(obj), n(obj.replace(b'"timing__', b'"other__')))
        with self.assertRaises(ValueError):
            n(b'{"timing__setup__ws":["nonfinite","Infinity"]}')

    def test_records(self):
        dates = bytes.fromhex("001c0102") + bytes(24) + bytes.fromhex("001c0502") + bytes(24)
        test = dates + bytes.fromhex("00060206000000040400")
        changed = bytearray(test)
        changed[4] ^= 1
        self.assertEqual(normalize_gds(test), normalize_gds(changed))
        changed[-5] ^= 1
        self.assertNotEqual(normalize_gds(test), normalize_gds(changed))
        with self.assertRaises(ValueError):
            normalize_gds(test[:-1])

    def test_required_slack_is_finite(self):
        (meta, data), _ = unpack()
        # A separate, optional r2r summary cannot replace a required finite slack.
        import json
        m = json.loads(data["final/metrics.json"])
        m["timing__setup__ws"] = float("inf")
        data["final/metrics.json"] = json.dumps(m).encode()
        with self.assertRaisesRegex(ValueError, "setup timing"):
            check(meta, data)

    def test_portable_review(self):
        values = {"b": b"test", "a/n": formatted({"trial_count":0})}
        data = archive(values)
        self.assertEqual(archive(dict(reversed(list(values.items())))), data)
        self.assertEqual(from_zip(data), values)
