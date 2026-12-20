"""Check the wiring from the one-tile command source to the read registers."""

import unittest

from . import carrytile as fw


class CommonHost(unittest.TestCase):
    def test_exposure(self):
        trials = list(fw.trials())
        self.assertEqual(len(set(trials)), 792)
        for trial in trials:
            a, q = trial.operands()
            actual = 0
            while (a ^ q) & (1 << actual):
                actual += 1
            self.assertEqual(actual, trial.ones)
            cycles = list(trial.cycles())
            self.assertEqual(len(cycles), 37)
            self.assertEqual(cycles[0:3], [(0, 0, 0, False)] * 3)
            self.assertEqual(cycles[14:18], [(1, 193, 173, False)] * 4)
            self.assertEqual(
                [b for _, b, _, sample in cycles if sample], [*range(8), *range(16, 27)]
            )
            out = trial.expected()
            self.assertEqual(trial.inspect(out)["errors"], [])
            twin = trial._replace(
                carry=1 - trial.carry, inhibit=not trial.inhibit
            ).expected()
            self.assertEqual(twin[:12], out[:12])
            self.assertEqual(twin[14:], out[14:])

    def test_raw(self):
        t = fw.Trial(1, 32, 1, False, False)
        raw = t.expected()
        self.assertEqual(raw[:8], b"\xff" * 8)
        for j, addr in enumerate(fw.READS):
            damaged = bytearray(raw)
            damaged[j] ^= 1
            r = t.inspect(bytes(damaged))
            self.assertEqual(r["errors"], [addr])
            self.assertEqual(r["raw"], damaged.hex())
        for blob in (raw[:-1], raw + bytes(1), list(raw)):
            with self.assertRaises(ValueError):
                t.inspect(blob)

    def test_bad_field(self):
        t = next(fw.trials())
        for k, val in (
            ("family", -1),
            ("ones", 33),
            ("carry", False),
            ("bypass", 0),
            ("inhibit", None),
        ):
            with self.assertRaises(ValueError):
                t._replace(**{k: val}).writes()
