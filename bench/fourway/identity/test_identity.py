"""Adversarial tests. Diagnosis of one role never authorizes use of a bad trace."""

import itertools
import unittest

from manufacturing.records import digest

from . import carrier, formal, reader
from . import signatures as sig


class RegisterRoles(unittest.TestCase):
    def test_scope(self):
        ref = reader.masks()[1:]
        self.assertEqual(sig.quality(ref)["distance"], 4)
        self.assertEqual(sig.longest(ref), 2)
        self.assertEqual(sig.columns(ref)[0], (28, 28, 2, 28, 2, 2, 28, 2))
        for count in range(1, 8):
            self.assertLess(max(min(w, count - w) for w in range(count + 1)), 4)
        for bad in ((), (-1,), (16,), (True,), (3.0, *ref[1:])):
            with self.assertRaises(ValueError):
                sig.columns(bad)

    def test_ambiguous_and_wrong(self):
        # Three equal challenges cannot protect two constant responses
        # against one erasure and one arbitrary substitution.
        self.assertIsNone(sig.decode((0, 0, 0), [None, 2, 28]))
        self.assertIsNone(sig.decode((15,), [28]))
        order = reader.masks()[1:]
        self.assertIsNone(sig.decode(order, [None, None, *([28] * 6)]))
        for x in ([1], [-1] * 8, [256] * 8, [False] * 8, [0.5] * 8):
            with self.assertRaises(ValueError):
                sig.decode(order, x)

    def test_ordinal_faults(self):
        order = reader.masks()[1:]
        for method, x in zip(sig.NAMES, sig.columns(order), strict=True):
            for missing, bad in itertools.permutations(range(8), 2):
                data = list(x)
                data[missing] = None
                data[bad] = 30 - data[bad]
                self.assertEqual(sig.decode(order, data), (method, 1, 1))
        damaged = bytearray(reader.replies("four"))
        offset = 256 + 224 + 6
        damaged[offset] = damaged[offset + 16] = 2
        info = reader.analyze("four", bytes(damaged))
        self.assertFalse(info["exact"])
        self.assertEqual(info["diagnosis"][0], ("direct", 1, 0))
        damaged[offset + 16] = 28
        info = reader.analyze("four", bytes(damaged))
        self.assertFalse(info["exact"])
        self.assertEqual(info["diagnosis"][0], ("direct", 0, 1))

    def test_protocol(self):
        code, doc = reader.contract()
        self.assertEqual(len(code.splitlines()), 2493)
        self.assertEqual(digest(code), doc["program"])
        for key in reader.MODES:
            data = reader.replies(key)
            self.assertEqual(len(data), 2304)
            self.assertTrue(reader.analyze(key, data)["exact"])
            self.assertFalse(
                reader.analyze("exchange4" if key == "four" else "four", data)["exact"]
            )
            for changed in (data[1:], data + b"\0", bytearray(data)):
                with self.assertRaises(ValueError):
                    reader.analyze(key, changed)
            for index in (0, 16, 31, 45, 63, 223, 224, 225, 241, 255, 256, 2303):
                damaged = bytearray(data)
                damaged[index] ^= 255
                self.assertFalse(reader.analyze(key, bytes(damaged))["exact"])
        self.assertEqual(
            reader.replies("four")[:256], reader.replies("exchange4")[:256]
        )

    def test_site_coverage(self):
        for reverse in (True, False):
            grid = carrier.placement(reverse)
            self.assertEqual(len({(m, b) for m, b, _ in grid}), 16)
            trial = b"".join(
                reader.replies(reader.mode_at(32 * m + b, reverse))
                for m, b, _ in grid[2:]
            )
            self.assertEqual(len(reader.validate(reverse, trial)), 14)
            with self.assertRaisesRegex(ValueError, "identity"):
                reader.validate(not reverse, trial)
            for changed in (trial[:-1], trial + trial[:1], trial[2304:] + trial[:2304]):
                with self.assertRaises(ValueError):
                    reader.validate(reverse, changed)
            # An alias between two equal assignments is externally invisible.
            self.assertEqual(trial[:2304], trial[2304:4608])
        for selector in (0, 750, 2, 672):
            with self.assertRaises(ValueError):
                reader.mode_at(selector, False)

    def test_substitute(self):
        ref, other, mutant, _ = formal.sources()
        self.assertEqual(mutant.replace(formal.REPLACEMENT, formal.ORIGINAL), ref)
        self.assertNotEqual(mutant, other)
        with self.assertRaises(ValueError):
            formal.mutation(other)


if __name__ == "__main__":
    unittest.main()
